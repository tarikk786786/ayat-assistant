"""
providers/llm_multibrain.py — Unified 9-provider AI Brain adapter for AYAT.

Connects core/multi_brain.py (Gemini, OpenRouter, DeepSeek, NVIDIA NIM,
Hugging Face, Groq, AI/ML API, Sarvam AI, Ollama) into the providers/
registry and engine_pipeline so normal conversations automatically use
task-based model routing, failover, and shared memory.
"""
from __future__ import annotations

import asyncio
from typing import Any, AsyncIterator

from .base import DEFAULT_CAPS, Field, FunctionCall


class MultiBrainLLM:
    def __init__(self, cfg: dict | None = None):
        cfg = cfg or {}
        self.task = str(cfg.get("task") or "auto").strip() or "auto"
        self.prefer_local = bool(cfg.get("prefer_local", False))
        self.caps = dict(DEFAULT_CAPS)

    def _classify_task(self, text: str) -> str:
        if self.task != "auto":
            return self.task
        tl = text.lower()
        if any(k in tl for k in ("code", "python", "bug", "function", "refactor", "git", "sql")):
            return "coding"
        if any(k in tl for k in ("why", "analyze", "compare", "plan", "architecture", "reason")):
            return "reasoning"
        if any(k in tl for k in ("image", "screenshot", "photo", "camera", "look at")):
            return "vision"
        return "general"

    def _extract_prompt(self, messages: list[dict]) -> tuple[str, str]:
        sys_parts: list[str] = []
        conv_parts: list[str] = []
        for m in messages or []:
            role = m.get("role", "user")
            content = m.get("content", "")
            if isinstance(content, list):
                content = " ".join(
                    p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text"
                )
            text = str(content or "").strip()
            if not text:
                continue
            if role == "system":
                sys_parts.append(text)
            else:
                conv_parts.append(f"{role}: {text}")
        prompt = "\n".join(conv_parts[-8:]) if conv_parts else "Hello"
        system_prompt = "\n".join(sys_parts)
        return prompt, system_prompt

    def complete(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        *,
        timeout: float | None = None,
        temperature: float | None = None,
    ) -> tuple[str, list[FunctionCall]]:
        from core.multi_brain import chat_with_fallback

        prompt, system_prompt = self._extract_prompt(messages)
        task_kind = self._classify_task(prompt)
        full_prompt = f"{system_prompt}\n\n{prompt}".strip() if system_prompt else prompt
        if self.prefer_local:
            from core.multi_brain import _call_openai_compat, PROVIDERS
            try:
                cfg = PROVIDERS["ollama"]
                local_res = _call_openai_compat(cfg["base_url"], "", cfg["models"][0], full_prompt, timeout=timeout or 20.0)
                if local_res.get("ok"):
                    return str(local_res.get("text") or ""), []
            except Exception:
                pass
        res = chat_with_fallback(full_prompt, task_type=task_kind, timeout=timeout or 20.0)
        if not res.get("ok"):
            raise RuntimeError(res.get("error") or "All MultiBrain providers failed")
        return str(res.get("text") or ""), []

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        *,
        stream: bool = True,
        temperature: float | None = None,
    ) -> AsyncIterator[dict]:
        text, calls = await asyncio.to_thread(
            self.complete, messages, tools, temperature=temperature
        )
        if text:
            yield {"text": text}
        if calls:
            yield {"tool_calls": calls}

    def probe(self, check_vision: bool = False) -> tuple[bool, str]:
        from core.multi_brain import get_brain_dashboard

        dash = get_brain_dashboard()
        avail = [p["id"] for p in dash.get("providers", []) if p.get("configured")]
        if not avail:
            return False, "No AI providers configured in .env or environment."
        return True, f"MultiBrain ready ({len(avail)} configured: {', '.join(avail[:5])})"


def _make(cfg: dict) -> MultiBrainLLM:
    return MultiBrainLLM(cfg)


PROVIDER = {
    "id": "ayat_multibrain",
    "kind": "llm",
    "label": "AYAT Unified Multi-Brain (Auto Router)",
    "hint": "Automatically routes across Gemini, OpenRouter, DeepSeek, NVIDIA, Groq, HF, AI/ML API, Sarvam & Ollama with failover",
    "requires": (),
    "catalog": (
        {
            "id": "auto",
            "label": "AYAT Unified Multi-Brain (9-Provider Auto Fallback)",
            "note": "task-aware routing · cloud-to-local failover · shared memory",
            "local": False,
            "values": {"task": "auto", "prefer_local": False},
        },
        {
            "id": "offline_first",
            "label": "AYAT Multi-Brain (Local Ollama First)",
            "note": "prefers local Ollama, falls back to configured cloud providers",
            "local": True,
            "values": {"task": "auto", "prefer_local": True},
        },
    ),
    "needs": (
        Field("task", "Default task routing", kind="choice", choices=("auto", "general", "coding", "reasoning", "vision"), default="auto", required=False),
        Field("prefer_local", "Prefer local offline Ollama first", kind="bool", default=False, required=False),
    ),
    "caps": dict(DEFAULT_CAPS),
    "factory": _make,
}


def available() -> bool:
    return True
