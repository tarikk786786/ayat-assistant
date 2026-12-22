"""
core/continuous_discovery.py — Continuous Discovery & Upgrade Center for AYAT.
Discovers & evaluates free, open-source technologies across GitHub, Hugging Face,
PyPI, npm, and MCP registries daily and on demand.
Never auto-installs dependencies or modifies production code without approval.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Optional

from core.security_hub import audit_event, wrap_untrusted

from core.paths import data_dir

BASE_DIR = data_dir()
DISCOVERY_FILE = BASE_DIR / "config" / "discovery_center.json"
_DAILY_SEC = 24 * 3600


def _fetch_json(url: str, timeout: float = 10.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "AYAT-ContinuousDiscovery/1.0", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def discover_github_tech(topic: str, limit: int = 4) -> list[dict[str, Any]]:
    q = urllib.parse.quote_plus(topic)
    data = _fetch_json(f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page={limit}")
    out = []
    for r in data.get("items") or []:
        lic = (r.get("license") or {}).get("spdx_id") or "Unknown"
        out.append({
            "source": "GitHub",
            "name": r.get("full_name", ""),
            "stars": r.get("stargazers_count", 0),
            "license": lic,
            "free_open_source": lic not in ("NOASSERTION", "Proprietary"),
            "description": (r.get("description") or "")[:160],
            "url": r.get("html_url", ""),
        })
    return out


def discover_huggingface_models(query: str = "kokoro hindi tts", limit: int = 4) -> list[dict[str, Any]]:
    q = urllib.parse.quote_plus(query)
    data = _fetch_json(f"https://huggingface.co/api/models?search={q}&sort=downloads&direction=-1&limit={limit}")
    out = []
    for m in data if isinstance(data, list) else []:
        out.append({
            "source": "HuggingFace",
            "name": m.get("id", ""),
            "downloads": m.get("downloads", 0),
            "likes": m.get("likes", 0),
            "pipeline_tag": m.get("pipeline_tag", ""),
            "url": f"https://huggingface.co/{m.get('id', '')}",
        })
    return out


def check_pypi_package(pkg: str) -> dict[str, Any]:
    try:
        data = _fetch_json(f"https://pypi.org/pypi/{urllib.parse.quote(pkg)}/json")
        info = data.get("info") or {}
        return {
            "source": "PyPI",
            "name": info.get("name", pkg),
            "latest_version": info.get("version", ""),
            "license": info.get("license") or "See PyPI",
            "summary": (info.get("summary") or "")[:140],
            "approval_required": True,
        }
    except Exception as e:
        return {"source": "PyPI", "name": pkg, "error": str(e)}


def check_npm_package(pkg: str) -> dict[str, Any]:
    try:
        data = _fetch_json(f"https://registry.npmjs.org/{urllib.parse.quote(pkg)}/latest")
        return {
            "source": "npm",
            "name": data.get("name", pkg),
            "latest_version": data.get("version", ""),
            "license": data.get("license", ""),
            "description": (data.get("description") or "")[:140],
            "approval_required": True,
        }
    except Exception as e:
        return {"source": "npm", "name": pkg, "error": str(e)}


def run_discovery_sweep(force: bool = False) -> dict[str, Any]:
    """Run safe discovery across GitHub, Hugging Face, PyPI, and npm (no installs)."""
    prev = {}
    try:
        if DISCOVERY_FILE.exists():
            prev = json.loads(DISCOVERY_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass

    now = int(time.time())
    if not force and prev and (now - int(prev.get("timestamp", 0))) < _DAILY_SEC:
        return {**prev, "skipped": True, "message": "Discovery ran within last 24h."}

    discoveries: dict[str, Any] = {
        "timestamp": now,
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "approval_required_for_install": True,
        "github_voice_ai": [],
        "huggingface_hindi_tts": [],
        "pypi_checks": [],
        "npm_checks": [],
        "recommendations": [
            {"target": "Kokoro-82M (hf_alpha / hf_beta)", "benefit": "Offline Hindi/English neural TTS (~330 MB)", "risk": "Requires kokoro>=0.9 + soundfile install approval"},
            {"target": "faster-whisper", "benefit": "Offline multilingual STT", "risk": "Optional package install"},
            {"target": "mcp", "benefit": "Live stdio/SSE MCP tool execution", "risk": "Optional package install"},
        ],
    }

    try:
        discoveries["github_voice_ai"] = discover_github_tech("kokoro tts OR hindi tts", limit=3)
    except Exception as e:
        discoveries["github_error"] = str(e)

    try:
        discoveries["huggingface_hindi_tts"] = discover_huggingface_models("kokoro", limit=3)
    except Exception as e:
        discoveries["hf_error"] = str(e)

    discoveries["pypi_checks"] = [check_pypi_package(p) for p in ("kokoro", "deepeval", "mcp")]
    discoveries["npm_checks"] = [check_npm_package("@modelcontextprotocol/sdk")]
    discoveries["wrapped_preview"] = wrap_untrusted("continuous_discovery", json.dumps(discoveries["github_voice_ai"][:2]))

    DISCOVERY_FILE.parent.mkdir(parents=True, exist_ok=True)
    DISCOVERY_FILE.write_text(json.dumps(discoveries, indent=2), encoding="utf-8")
    audit_event("continuous_discovery_sweep", {"github": len(discoveries["github_voice_ai"]), "hf": len(discoveries["huggingface_hindi_tts"])})
    return discoveries


_stop_event = threading.Event()


def start_daily_discovery(log_fn: Optional[Callable[[str], None]] = None) -> None:
    """Run startup missed-run recovery and recur every 24h while AYAT runs."""
    def _worker():
        if _stop_event.wait(10.0):
            return
        while not _stop_event.is_set():
            try:
                r = run_discovery_sweep(force=False)
                if log_fn and not r.get("skipped"):
                    log_fn("SYS: Continuous Discovery sweep updated Upgrade Center.")
            except Exception:
                pass
            # Re-check every 6 hours so long-running sessions catch the 24h mark cleanly
            if _stop_event.wait(6 * 3600.0):
                break
    threading.Thread(target=_worker, name="ayat-discovery", daemon=True).start()
