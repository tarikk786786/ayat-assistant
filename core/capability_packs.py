"""Single-authority fail-closed capability pack registry for native AYAT.

Adapted from AYAT-1 Rev31 into the authoritative Python/PyQt6 desktop app.
Zero competing Node.js brain, zero offline conversational LLM, zero Ollama.
"""
from __future__ import annotations

from typing import Any

CAPABILITY_PACKS: tuple[dict[str, Any], ...] = (
    {"id": "native_core", "label": "Native PyQt6 HUD, Quantum Reactor & main.py", "enabled_default": True, "permission": "owner", "state": "ACTIVE"},
    {"id": "voice_live", "label": "Multilingual Female Voice & Interruption", "enabled_default": True, "permission": "owner+mic", "state": "ACTIVE_NEURAL_OR_LIVE"},
    {"id": "whisper_cpp_vad", "label": "Pinned Whisper.cpp b5907 + Silero VAD 6.2.0", "enabled_default": False, "permission": "owner+local-stt", "state": "OPT_IN_READY"},
    {"id": "omniroute_router", "label": "Loopback OmniRoute 3.8.56 Router", "enabled_default": False, "permission": "owner+loopback-key", "state": "OPT_IN_UNVERIFIED"},
    {"id": "encrypted_recovery", "label": "AYAT_ENCRYPTED_RECOVERY_1 (PBKDF2 600k + AES-256-GCM)", "enabled_default": True, "permission": "owner", "state": "READY"},
    {"id": "device_status_v1", "label": "Ed25519 Read-Only Device Status (ayat.device.v1)", "enabled_default": True, "permission": "owner+device-consent", "state": "READY_LOOPBACK_ONLY"},
    {"id": "cdp_preview", "label": "Read-Only Loopback CDP Browser Preview (960x540)", "enabled_default": False, "permission": "owner+preview-consent", "state": "OPT_IN_READY"},
    {"id": "safe_calc", "label": "Deterministic Zero-Eval Local Calculator", "enabled_default": True, "permission": "owner", "state": "READY"},
    {"id": "accounts_oauth", "label": "OAuth / Gmail / Calendar / Outlook", "enabled_default": False, "permission": "owner+oauth", "state": "NEEDS_AUTH"},
    {"id": "messaging", "label": "WhatsApp Business / Telegram Bot", "enabled_default": False, "permission": "owner+approval", "state": "NEEDS_AUTH"},
    {"id": "mcp_local", "label": "Trusted Local MCP Registry & Discovery", "enabled_default": False, "permission": "owner+trust", "state": "OPT_IN_READY"},
    {"id": "live_tv", "label": "Native Live TV (Public IPTV-org / Free-TV)", "enabled_default": True, "permission": "owner", "state": "READY_ON_DEMAND"},
    {"id": "life_intelligence", "label": "Contextual Quiet-Hours / Life Policy", "enabled_default": True, "permission": "owner", "state": "READY"},
    {"id": "resource_governor", "label": "Hardware RAM/CPU Governor", "enabled_default": True, "permission": "owner", "state": "READY"},
)


def capability_summary() -> dict[str, Any]:
    """Return truthful live capability status bound to emergency stop state."""
    from core.security_hub import is_emergency_stopped

    stopped = is_emergency_stopped()
    return {
        "schema": "ayat.native.capabilities.rev31",
        "primary_app": "python-pyqt6-native",
        "competing_node_brain": False,
        "offline_llm_required": False,
        "ollama_required": False,
        "emergency_stopped": stopped,
        "packs": [
            {
                **p,
                "effective_state": "FENCED_EMERGENCY_STOP" if stopped and p["id"] != "native_core" else p["state"],
            }
            for p in CAPABILITY_PACKS
        ],
    }
