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


def _valid_fields(args: dict, schema: dict) -> bool:
    """Check simple declared fields without coercing model output into actions."""
    if not isinstance(schema, dict):
        return False
    fields = schema.get("properties", {})
    if not isinstance(fields, dict):
        return False
    types = {"string": (str,), "integer": (int,), "number": (int, float),
             "boolean": (bool,), "object": (dict,), "array": (list,), "null": (type(None),)}
    for key, value in args.items():
        if key not in fields and schema.get("additionalProperties") is False:
            return False
        spec = fields.get(key, {})
        if not isinstance(spec, dict):
            return False
        kind = str(spec.get("type", "")).lower()
        if kind in types and type(value) not in types[kind]:
            return False
        if "enum" in spec and value not in spec["enum"]:
            return False
        if kind in ("integer", "number"):
            import math
            if (isinstance(value, float) and not math.isfinite(value)
                    or "minimum" in spec and value < spec["minimum"]
                    or "maximum" in spec and value > spec["maximum"]):
                return False
    return True


class MultiBrainLLM:
    def __init__(self, cfg: dict | None = None):
        cfg = cfg or {}
        self.task = str(cfg.get("task") or "auto").strip() or "auto"
        self.prefer_local = bool(cfg.get("prefer_local", False))
        self.caps = dict(DEFAULT_CAPS)
        # Only the explicitly selected vision mode may forward pipeline images.
        self.caps["vision"] = self.task == "vision"

    def _classify_task(self, text: str) -> str:
        from core.adaptive_intelligence import plan_turn
        return plan_turn(text, requested=self.task).task

    @staticmethod
    def _latest_user_text(messages: list[dict]) -> str:
        for message in reversed(messages or []):
            if message.get("role", "user") != "user":
                continue
            content = message.get("content", "")
            if isinstance(content, list):
                return " ".join(str(p.get("text") or "") for p in content
                                if isinstance(p, dict) and p.get("type") == "text")
            return str(content or "")
        return ""

    def _extract_prompt(self, messages: list[dict]) -> tuple[str, str, list[dict]]:
        sys_parts: list[str] = []
        conv_parts: list[str] = []
        images: list[dict] = []
        for m in messages or []:
            role = m.get("role", "user")
            content = m.get("content", "")
            # Images belong to the current user turn. Retain older textual
            # context, but never upload a previous photo with a new request.
            if role == "user":
                images.clear()
            if isinstance(content, list):
                txt_bits = []
                for p in content:
                    if not isinstance(p, dict):
                        continue
                    if p.get("type") == "text":
                        txt_bits.append(p.get("text", ""))
                    elif role == "user" and p.get("type") in ("image", "image_url"):
                        images.append(p)
                content = " ".join(txt_bits)
            text = str(content or "").strip()
            if not text and role == "user" and images:
                text = "Describe the image."
            if not text:
                continue
            if role == "system":
                sys_parts.append(text)
            else:
                conv_parts.append(f"{role}: {text}")
        prompt = "\n".join(conv_parts[-8:]) if conv_parts else "Hello"
        system_prompt = "\n".join(sys_parts)
        return prompt, system_prompt, images

    def complete(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        *,
        timeout: float | None = None,
        temperature: float | None = None,
    ) -> tuple[str, list[FunctionCall]]:
        import json as _json
        from core.multi_brain import chat_with_fallback

        prompt, system_prompt, images = self._extract_prompt(messages)
        from core.adaptive_intelligence import plan_turn, is_social_turn
        policy = plan_turn(self._latest_user_text(messages), has_images=bool(images),
                           requested=self.task)
        task_kind = policy.task
        tool_note = ""
        if policy.task == "fast" and is_social_turn(self._latest_user_text(messages)) and not images:
            # A bare greeting or thanks requires no tools. Keep the model's
            # response contextual, but do not send a huge action schema.
            tools = None
            tool_note = "\nReply as a brief, natural spoken conversation. No tools or task narration."
        if tools:
            tools = [t.get("function", t) for t in tools if isinstance(t, dict)]
            names = [t.get("name", "") for t in tools if isinstance(t, dict) and t.get("name")]
            if names:
                tool_note = (
                    "\n\nAvailable tools (if you need to invoke one, respond ONLY with JSON "
                    '{"tool_call": {"name": "<name>", "args": {...}}}): '
                    + _json.dumps([{"name": t["name"], "description": t.get("description", ""),
                                    "parameters": t.get("parameters", {})}
                                   for t in tools if isinstance(t, dict) and t.get("name")],
                                  ensure_ascii=False)
                )
        full_prompt = f"{system_prompt}{tool_note}\n\n{prompt}".strip() if (system_prompt or tool_note) else prompt
        preferred = "ollama" if self.prefer_local else None
        res = chat_with_fallback(
            full_prompt,
            task_type=task_kind,
            preferred=preferred,
            timeout=timeout or 20.0,
            images=images or None,
            use_cache=False,
            max_attempts=policy.attempts,
            total_deadline_s=min(policy.deadline, timeout) if timeout is not None else policy.deadline,
        )
        if not res.get("ok"):
            raise RuntimeError(res.get("error") or "All MultiBrain providers failed")
        raw_text = str(res.get("text") or "").strip()
        if raw_text.startswith("{") and '"tool_call"' in raw_text:
            try:
                from core.security_hub import is_emergency_stopped
                if is_emergency_stopped():
                    return "Emergency stop is active; tool execution blocked.", []
                allowed = {
                    str(t["name"]): t
                    for t in (tools or [])
                    if isinstance(t, dict) and t.get("name")
                }
                parsed = _json.loads(raw_text)
                tc = parsed.get("tool_call") or {}
                tc_name = str(tc.get("name") or "").strip() if isinstance(tc, dict) else ""
                tc_args = tc.get("args") if isinstance(tc, dict) else None
                if tc_name and tc_name in allowed:
                    if tc_args is None:
                        tc_args = {}
                    if not isinstance(tc_args, dict):
                        return f"Rejected tool call '{tc_name}': invalid argument payload.", []
                    schema = allowed[tc_name].get("parameters") or {}
                    req_fields = schema.get("required") or [] if isinstance(schema, dict) else []
                    missing = [r for r in req_fields if r not in tc_args]
                    if missing:
                        return f"Rejected tool call '{tc_name}': missing required fields {missing}.", []
                    if not _valid_fields(tc_args, schema):
                        return f"Rejected tool call '{tc_name}': invalid field values.", []
                    return "", [FunctionCall(id=f"mb_{tc_name}", name=tc_name, args=dict(tc_args))]
                if tc_name:
                    return f"Rejected unauthorized tool '{tc_name}'.", []
            except (TypeError, ValueError, AttributeError):
                return "The tool request was invalid. No action was taken.", []
            return "The tool request was incomplete. No action was taken.", []
        return raw_text, []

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
        from core.multi_brain import PROVIDERS, select_provider_chain

        vision = check_vision or self.caps["vision"]
        if vision and not self.caps["vision"]:
            return False, "Select vision routing to enable pipeline images."
        chain = select_provider_chain("vision" if vision else self.task)
        if vision:
            chain = [p for p in chain if p != "gemini" and "vision" in PROVIDERS[p]["caps"]]
        elif self.prefer_local:
            chain = select_provider_chain("offline") + chain
        if not chain:
            return False, "No eligible provider for this route. Check configuration and cooldowns."
        return True, "Configured routes (connectivity untested): " + ", ".join(chain)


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
