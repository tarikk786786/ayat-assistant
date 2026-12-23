"""
core/multi_brain.py — Intelligent Multi-Provider AI Brain Router for AYAT.

Integrates:
  - Gemini & Gemini Live (via core.gemini)
  - OpenRouter, DeepSeek, NVIDIA NIM, Hugging Face, Groq, AI/ML API
  - Ollama (offline local fallback)
  - Sarvam AI (Hindi/Hinglish STT & TTS)

Loads credentials securely from environment variables (supporting multiple
comma-separated keys for quota rotation), ignores unconfigured providers,
caches responses, enforces rate-limit cooldowns, injects shared persistent
memory across all models, and tracks availability & latency.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Any

import httpx

from core.security_hub import audit_event
from core.voice_guard import build_personality_context

from core.paths import data_dir

BASE_DIR = data_dir()
STATS_FILE = BASE_DIR / "config" / "brain_stats.json"
ENV_FILE = BASE_DIR / ".env"


def _load_dotenv_once() -> None:
    """Load key=value pairs from gitignored .env into os.environ (setdefault)."""
    if not ENV_FILE.exists():
        return
    try:
        for line in ENV_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k, v = k.strip(), v.strip()
            if k and v:
                os.environ.setdefault(k, v)
    except Exception:
        pass


_load_dotenv_once()

_lock = threading.RLock()
_cooldowns: dict[str, float] = {}
_key_idx: dict[str, int] = {}
_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL = 180.0
_CACHE_MAX = 128
_tls = threading.local()

PROVIDERS: dict[str, dict[str, Any]] = {
    "gemini": {
        "label": "Google Gemini & Live",
        "env_keys": ("GEMINI_API_KEYS", "GEMINI_API_KEY"),
        "base_url": "gemini_sdk",
        "default_model": "gemini-3.5-flash",
        "free_or_local": True,
        "caps": ("voice", "vision", "coding", "reasoning", "automation"),
    },
    "ollama": {
        "label": "Ollama (Offline Local)",
        "env_keys": (),
        "base_url": "http://127.0.0.1:11434/v1",
        "tags_url": "http://127.0.0.1:11434/api/tags",
        "default_model": "llama3.2",
        "free_or_local": True,
        "caps": ("coding", "reasoning", "automation", "offline"),
    },
    "groq": {
        "label": "Groq",
        "env_keys": ("GROQ_API_KEYS", "GROQ_API_KEY"),
        "base_url": "https://api.groq.com/openai/v1",
        "default_model": "openai/gpt-oss-120b",
        "free_or_local": True,
        "caps": ("fast", "coding", "reasoning", "automation"),
    },
    "openrouter": {
        "label": "OpenRouter",
        "env_keys": ("OPENROUTER_API_KEYS", "OPENROUTER_API_KEY"),
        "base_url": "https://openrouter.ai/api/v1",
        "default_model": "google/gemma-4-26b-a4b-it:free",
        "free_or_local": True,
        "caps": ("vision", "coding", "reasoning", "automation"),
    },
    "deepseek": {
        "label": "DeepSeek",
        "env_keys": ("DEEPSEEK_API_KEYS", "DEEPSEEK_API_KEY"),
        "base_url": "https://api.deepseek.com/v1",
        "default_model": "deepseek-chat",
        "free_or_local": False,
        "caps": ("coding", "reasoning"),
    },
    "nvidia": {
        "label": "NVIDIA NIM",
        "env_keys": ("NVIDIA_API_KEYS", "NVIDIA_API_KEY"),
        "base_url": "https://integrate.api.nvidia.com/v1",
        "default_model": "google/gemma-3-12b-it",
        "fast_model": "google/gemma-3-4b-it",
        "vision_model": "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning",
        "free_or_local": True,
        "caps": ("coding", "reasoning", "vision"),
    },
    "huggingface": {
        "label": "Hugging Face Inference",
        "env_keys": ("HF_TOKENS", "HF_TOKEN", "HUGGINGFACE_TOKEN", "HUGGINGFACE_API_KEY"),
        "base_url": "https://router.huggingface.co/v1",
        "default_model": "Qwen/Qwen2.5-72B-Instruct",
        "free_or_local": True,
        "caps": ("coding", "reasoning"),
    },
    "aimlapi": {
        "label": "AI/ML API",
        "env_keys": ("AIML_API_KEYS", "AIML_API_KEY"),
        "base_url": "https://api.aimlapi.com/v1",
        "default_model": "gpt-4o-mini",
        "free_or_local": False,
        "caps": ("coding", "reasoning", "vision"),
    },
    "sarvam": {
        "label": "Sarvam AI (Hindi/Hinglish STT & TTS)",
        "env_keys": ("SARVAM_API_KEYS", "SARVAM_API_KEY"),
        "base_url": "https://api.sarvam.ai",
        "default_model": "bulbul:v2",
        "free_or_local": False,
        "caps": ("voice", "hindi_stt", "hindi_tts"),
    },
}

TASK_ROUTING: dict[str, tuple[str, ...]] = {
    "voice": ("gemini", "sarvam"),
    "fast": ("groq", "ollama", "gemini", "openrouter", "nvidia", "huggingface"),
    "coding": ("ollama", "deepseek", "openrouter", "groq", "nvidia", "gemini", "huggingface", "aimlapi"),
    "reasoning": ("deepseek", "openrouter", "nvidia", "gemini", "groq", "huggingface", "ollama", "aimlapi"),
    "vision": ("gemini", "openrouter", "nvidia", "aimlapi"),
    "automation": ("groq", "ollama", "gemini", "openrouter", "deepseek"),
    "offline": ("ollama",),
}


def _provider_settings() -> dict:
    """One settings snapshot per selection. Pick up account changes on the next turn."""
    _load_dotenv_once()
    try:
        from memory.config_manager import load_api_keys
        return load_api_keys()
    except Exception:
        return {}


def _get_keys(provider_id: str, settings: dict | None = None) -> list[str]:
    if settings is None:
        settings = _provider_settings()
    meta = PROVIDERS.get(provider_id) or {}
    keys: list[str] = []
    if provider_id not in ("gemini", "ollama") and meta:
        local_key = str(settings.get("provider_" + provider_id + "_api_key") or "").strip()
        if len(local_key) > 8:
            keys.append(local_key)
    for env_name in meta.get("env_keys", ()):
        raw = os.environ.get(env_name, "").strip()
        if raw:
            for part in re.split(r"[\s,]+", raw):
                p = part.strip()
                if len(p) > 8 and p not in keys:
                    keys.append(p)
    if provider_id == "gemini" and not keys:
        gk = str(settings.get("gemini_api_key") or "").strip()
        if len(gk) > 15:
            keys.append(gk)
    return keys


def _next_key(provider_id: str) -> str | None:
    keys = _get_keys(provider_id)
    if not keys:
        return None
    with _lock:
        idx = _key_idx.get(provider_id, 0) % len(keys)
        _key_idx[provider_id] = idx + 1
        return keys[idx]


_orig_httpx_client = httpx.Client
_shared_http_client: httpx.Client | None = None


def _get_shared_http_client() -> httpx.Client:
    """Thread-safe keep-alive connection pool to eliminate per-turn TLS handshake latency."""
    global _shared_http_client
    with _lock:
        if _shared_http_client is None or _shared_http_client.is_closed:
            _shared_http_client = _orig_httpx_client(
                limits=httpx.Limits(max_connections=12, max_keepalive_connections=6),
                timeout=20.0,
            )
        return _shared_http_client


def _record_stat(provider_id: str, ok: bool, latency_ms: float, model: str = "") -> None:
    with _lock:
        data = {}
        try:
            if STATS_FILE.exists():
                data = json.loads(STATS_FILE.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        st = data.get(provider_id, {"calls": 0, "ok": 0, "fail": 0, "last_ms": 0.0, "model": ""})
        st["calls"] += 1
        if ok:
            st["ok"] += 1
        else:
            st["fail"] += 1
        st["last_ms"] = round(latency_ms, 1)
        if model:
            st["model"] = model
        st["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        data[provider_id] = st
        STATS_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def get_brain_dashboard() -> dict[str, Any]:
    stats = {}
    try:
        if STATS_FILE.exists():
            stats = json.loads(STATS_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    rows = []
    settings = _provider_settings()
    for pid, meta in PROVIDERS.items():
        keys = _get_keys(pid, settings)
        configured = bool(keys) or pid == "ollama"
        rows.append({
            "id": pid,
            "label": meta["label"],
            "configured": configured,
            "key_count": len(keys),
            "default_model": meta["default_model"],
            "free_or_local": meta["free_or_local"],
            "caps": list(meta["caps"]),
            "stats": stats.get(pid, {}),
        })
    return {"providers": rows, "task_routing": {k: list(v) for k, v in TASK_ROUTING.items()}}


def discover_provider_models(provider_id: str, timeout: float = 6.0) -> dict[str, Any]:
    meta = PROVIDERS.get(provider_id)
    if not meta:
        return {"ok": False, "error": f"Unknown provider: {provider_id}"}
    if provider_id == "gemini":
        from core.upgrader import discover_and_upgrade_models
        return discover_and_upgrade_models()
    if provider_id == "sarvam":
        return {"ok": bool(_get_keys("sarvam")), "models": ["bulbul:v2", "saarika:v2"], "note": "Sarvam Speech API"}

    key = _next_key(provider_id)
    if provider_id != "ollama" and not key:
        return {"ok": False, "configured": False, "error": f"{meta['label']} key not configured."}

    url = meta.get("tags_url") if provider_id == "ollama" else f"{meta['base_url']}/models"
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout) as client:
            r = client.get(url, headers=headers)
        dt = round((time.perf_counter() - t0) * 1000, 1)
        if r.status_code != 200:
            _record_stat(provider_id, False, dt)
            return {"ok": False, "status": r.status_code, "latency_ms": dt, "error": r.text[:160]}
        body = r.json()
        if provider_id == "ollama":
            models = [m.get("name") for m in (body.get("models") or []) if m.get("name")]
        else:
            models = [m.get("id") for m in (body.get("data") or []) if m.get("id")][:25]
        _record_stat(provider_id, True, dt, models[0] if models else meta["default_model"])
        return {"ok": True, "provider": provider_id, "latency_ms": dt, "models": models}
    except Exception as e:
        dt = round((time.perf_counter() - t0) * 1000, 1)
        _record_stat(provider_id, False, dt)
        return {"ok": False, "provider": provider_id, "latency_ms": dt, "error": str(e)}


def _shared_system_prompt() -> str:
    mem_str = ""
    try:
        from memory.memory_manager import format_memory_for_prompt, load_memory
        mem_str = format_memory_for_prompt(load_memory())
    except Exception:
        pass
    from core.language_policy import OUTPUT_LANGUAGE_POLICY
    return (
        "You are AYAT, Tarik's sweet, intelligent Indian Muslim AI companion.\n"
        + OUTPUT_LANGUAGE_POLICY
        + "\n"
        + build_personality_context()
        + ("\n" + mem_str if mem_str else "")
    )


def select_provider_chain(task_type: str = "reasoning") -> list[str]:
    order = TASK_ROUTING.get(task_type, TASK_ROUTING["reasoning"])
    now = time.monotonic()
    settings = _provider_settings()
    usable: list[str] = []
    for pid in order:
        if _cooldowns.get(pid, 0.0) > now:
            continue
        # Do not silently select paid-only connectors or probe a local model
        # that the user has not requested. Explicit provider preference remains
        # available for existing installations.
        if not PROVIDERS[pid].get("free_or_local"):
            continue
        if pid == "ollama":
            if task_type == "offline":
                usable.append(pid)
        elif _get_keys(pid, settings):
            usable.append(pid)
    return usable


def chat_with_fallback(
    prompt: str,
    task_type: str = "reasoning",
    timeout: float = 20.0,
    excluded_providers: set[str] | list[str] | tuple[str, ...] | None = None,
    max_attempts: int = 5,
    total_deadline_s: float = 35.0,
    use_cache: bool = False,
    preferred: str | None = None,
    images: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Execute prompt through intelligent task routing + bounded non-recursive fallback."""
    from core.adaptive_intelligence import ACCURACY_POLICY, plan_turn
    use_cache = bool(use_cache and not images and not plan_turn(prompt).fresh
                     and not excluded_providers and not preferred)
    sys_prompt = _shared_system_prompt() + "\n" + ACCURACY_POLICY
    cache_key = ""
    if use_cache:
        digest = hashlib.sha256(f"{task_type}\0{sys_prompt}\0{prompt}".encode("utf-8")).hexdigest()
        cache_key = f"{task_type}:{digest}"
        now = time.monotonic()
        with _lock:
            if cache_key in _cache:
                ts, val = _cache[cache_key]
                if now - ts < _CACHE_TTL:
                    return {**val, "cached": True}

    active_set = getattr(_tls, "active_providers", None)
    if active_set is None:
        active_set = set()
        _tls.active_providers = active_set
    excluded = set(excluded_providers or ()) | active_set

    chain = [p for p in select_provider_chain(task_type) if p != "sarvam" and p not in excluded]
    if preferred and preferred in PROVIDERS and preferred not in excluded and preferred != "sarvam":
        if _cooldowns.get(preferred, 0) <= time.monotonic() and (preferred == "ollama" or _get_keys(preferred)):
            chain = [preferred] + [p for p in chain if p != preferred]
    if images:
        # The Gemini text SDK path below does not forward images. Never silently
        # downgrade to text-only or pretend an image was seen.
        chain = [p for p in chain if p != "gemini" and "vision" in PROVIDERS[p]["caps"]]
    if not chain:
        return {"ok": False, "error": (
            "No usable configured image provider; image was not analyzed." if images else
            "No configured AI providers available (all excluded or unavailable).")}
    if images and len(images) > 4:
        return {"ok": False, "error": "At most four images per request; no partial analysis performed."}

    errors: list[str] = []
    deadline = time.monotonic() + max(0.0, float(total_deadline_s))
    attempts = 0

    for pid in chain:
        if attempts >= max_attempts or time.monotonic() >= deadline:
            errors.append("bounded budget/deadline reached")
            break
        attempts += 1
        rem_timeout = min(float(timeout), deadline - time.monotonic())
        if rem_timeout <= 0:
            break
        active_set.add(pid)
        t0 = time.perf_counter()
        try:
            if pid == "gemini":
                try:
                    from core import gemini
                    tier = gemini.FAST if task_type == "fast" else gemini.SMART
                    txt = gemini.text(
                        f"{sys_prompt}\n\nUser: {prompt}",
                        tier=tier,
                        timeout_ms=int(rem_timeout * 1000),
                        allow_multibrain=False,
                    )
                    dt = round((time.perf_counter() - t0) * 1000, 1)
                    if isinstance(txt, str) and txt.strip():
                        _record_stat("gemini", True, dt, tier)
                        res = {"ok": True, "provider": "gemini", "model": tier, "latency_ms": dt, "text": txt, "cached": False}
                        if use_cache and not images:
                            _store_cache(cache_key, res)
                        return res
                    errors.append("gemini: empty response")
                except Exception as e:
                    errors.append(f"gemini: {e}")
                    _record_stat("gemini", False, (time.perf_counter() - t0) * 1000)
                continue

            meta = PROVIDERS[pid]
            key = _next_key(pid)
            headers = {"Content-Type": "application/json"}
            if key:
                headers["Authorization"] = f"Bearer {key}"
            user_content: Any = prompt
            if images and "vision" in meta.get("caps", ()):
                parts: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
                for im in images[:4]:
                    if isinstance(im, dict):
                        if im.get("type") == "image_url" and im.get("image_url"):
                            parts.append({"type": "image_url", "image_url": im["image_url"]})
                        elif im.get("url"):
                            parts.append({"type": "image_url", "image_url": {"url": str(im["url"])}})
                        elif im.get("data"):
                            mime = str(im.get("mime_type") or "image/jpeg")
                            parts.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{im['data']}"}})
                if len(parts) != 1 + len(images):
                    errors.append(f"{pid}: unsupported image payload")
                    continue
                user_content = parts
            # Use a multimodal endpoint only with actual image input. Do
            # not query a remote model catalog on the interactive path.
            model = meta["default_model"]
            if images:
                model = meta.get("vision_model", model)
            elif task_type == "fast":
                model = meta.get("fast_model", model)
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": sys_prompt},
                    {"role": "user", "content": user_content},
                ],
                "temperature": 0.6,
            }
            try:
                if httpx.Client is _orig_httpx_client:
                    r = _get_shared_http_client().post(
                        f"{meta['base_url']}/chat/completions",
                        headers=headers,
                        json=payload,
                        timeout=rem_timeout,
                    )
                else:
                    with httpx.Client(timeout=rem_timeout) as client:
                        r = client.post(f"{meta['base_url']}/chat/completions", headers=headers, json=payload)
                dt = round((time.perf_counter() - t0) * 1000, 1)
                if r.status_code == 429:
                    _cooldowns[pid] = time.monotonic() + 120.0
                    _record_stat(pid, False, dt)
                    errors.append(f"{pid}: 429 rate limited")
                    continue
                if r.status_code != 200:
                    if r.status_code in (502, 503, 504):
                        _cooldowns[pid] = time.monotonic() + 15.0
                    _record_stat(pid, False, dt)
                    errors.append(f"{pid}: HTTP {r.status_code}")
                    continue
                txt = ((r.json().get("choices") or [{}])[0].get("message") or {}).get("content", "")
                if isinstance(txt, str) and txt.strip():
                    _record_stat(pid, True, dt, model)
                    res = {"ok": True, "provider": pid, "model": model, "latency_ms": dt, "text": txt, "cached": False}
                    if use_cache and not images:
                        _store_cache(cache_key, res)
                    return res
            except Exception as e:
                if isinstance(e, (httpx.TimeoutException, httpx.ConnectError)):
                    _cooldowns[pid] = time.monotonic() + 15.0
                dt = round((time.perf_counter() - t0) * 1000, 1)
                _record_stat(pid, False, dt)
                errors.append(f"{pid}: {e}")
        finally:
            active_set.discard(pid)

    return {"ok": False, "error": "All providers in fallback chain failed", "details": errors}


def _store_cache(k: str, v: dict[str, Any]) -> None:
    with _lock:
        if len(_cache) >= _CACHE_MAX:
            _cache.pop(next(iter(_cache)))
        _cache[k] = (time.monotonic(), v)


# ── Sarvam AI Hindi / Hinglish STT & TTS ──────────────────────────────────────

def sarvam_tts(text: str, language_code: str = "hi-IN", speaker: str = "anushka") -> dict[str, Any]:
    key = _next_key("sarvam")
    if not key:
        return {"ok": False, "error": "SARVAM_API_KEY not set in environment."}
    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                "https://api.sarvam.ai/text-to-speech",
                headers={"api-subscription-key": key, "Content-Type": "application/json"},
                json={
                    "inputs": [text[:500]],
                    "target_language_code": language_code,
                    "speaker": speaker,
                    "model": "bulbul:v2",
                },
            )
        dt = round((time.perf_counter() - t0) * 1000, 1)
        if r.status_code != 200:
            _record_stat("sarvam", False, dt)
            return {"ok": False, "status": r.status_code, "error": r.text[:200]}
        audios = r.json().get("audios") or []
        audio_bytes = base64.b64decode(audios[0]) if audios else b""
        _record_stat("sarvam", True, dt, "bulbul:v2")
        return {"ok": True, "latency_ms": dt, "bytes": len(audio_bytes), "audio_wav": audio_bytes}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def sarvam_stt(wav_bytes: bytes, language_code: str = "hi-IN") -> dict[str, Any]:
    key = _next_key("sarvam")
    if not key:
        return {"ok": False, "error": "SARVAM_API_KEY not set in environment."}
    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                "https://api.sarvam.ai/speech-to-text",
                headers={"api-subscription-key": key},
                files={"file": ("audio.wav", wav_bytes, "audio/wav")},
                data={"model": "saarika:v2", "language_code": language_code},
            )
        dt = round((time.perf_counter() - t0) * 1000, 1)
        if r.status_code != 200:
            _record_stat("sarvam", False, dt)
            return {"ok": False, "status": r.status_code, "error": r.text[:200]}
        _record_stat("sarvam", True, dt, "saarika:v2")
        return {"ok": True, "latency_ms": dt, "transcript": r.json().get("transcript", "")}
    except Exception as e:
        return {"ok": False, "error": str(e)}
