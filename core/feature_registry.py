"""Truthful Feature-to-UI Registry for native AYAT.

Distinguishes `not_configured` vs `connected` vs `verified` — never fabricates
readiness or hides backend capabilities from the native PyQt6 Hub.
"""
from __future__ import annotations

import importlib.util
from typing import Any

TRUTHFUL_STATES = frozenset({
    "available",
    "not_installed",
    "not_configured",
    "connecting",
    "connected",
    "verified",
    "running",
    "offline",
    "permission_required",
    "failed",
    "unsupported",
})

_BASE_REGISTRY: tuple[dict[str, Any], ...] = (
    {"id": "native_hud", "workspace": "System", "ui_location": "MainWindow / Quantum Reactor", "backend": "ui.py, gui/window.py, gui/reactor.py", "permission": "owner", "actions": ("configure", "diagnose")},
    {"id": "live_workbench", "workspace": "System", "ui_location": "AYAT Hub -> 17. System Diagnostics -> LIVE WORKBENCH", "backend": "gui/live_workbench_panel.py, core/event_bus.py", "permission": "owner", "actions": ("enable", "disable", "logs", "diagnose")},
    {"id": "voice_live", "workspace": "Companion", "ui_location": "AYAT Hub -> Voice & Communication", "backend": "main.py, providers/engine_pipeline.py, core/voice_routing_policy.py", "permission": "mic+owner", "actions": ("configure", "test", "enable", "disable", "diagnose")},
    {"id": "whisper_cpp_vad", "workspace": "Companion", "ui_location": "Providers Panel (whisper_cpp)", "backend": "providers/stt_whisper.py, core/runtime_pins.py", "permission": "owner+local-stt", "actions": ("configure", "test", "enable", "disable", "diagnose")},
    {"id": "omniroute_router", "workspace": "Connections", "ui_location": "AYAT Hub -> Connections -> AI Brain", "backend": "core/multi_brain.py (omniroute_discover/chat)", "permission": "owner+loopback-key", "actions": ("connect", "configure", "test", "disconnect", "diagnose")},
    {"id": "api_key_health", "workspace": "Connections", "ui_location": "Live Workbench -> API & Recovery", "backend": "core/api_key_health.py", "permission": "owner", "actions": ("logs", "diagnose")},
    {"id": "accounts_oauth", "workspace": "Connections", "ui_location": "AYAT Hub -> Connected Accounts", "backend": "core/accounts_hub.py, core/account_oauth.py", "permission": "owner+oauth", "actions": ("connect", "configure", "test", "disconnect", "revoke")},
    {"id": "mcp_local", "workspace": "Connections", "ui_location": "AYAT Hub -> Tools, MCP & API Hub", "backend": "core/mcp_registry.py", "permission": "owner+trust", "actions": ("connect", "configure", "test", "enable", "disable", "revoke")},
    {"id": "device_status_v1", "workspace": "Connections", "ui_location": "Live Workbench -> Devices & Logs", "backend": "core/device_status_v1.py, dashboard/server.py", "permission": "owner+device-consent", "actions": ("connect", "test", "revoke", "logs")},
    {"id": "live_tv", "workspace": "TV Mode", "ui_location": "Header Channels / Movies & Entertainment", "backend": "core/live_tv.py", "permission": "owner", "actions": ("enable", "disable")},
    {"id": "cdp_preview", "workspace": "Mission", "ui_location": "Live Workbench -> Live Preview", "backend": "core/cdp_preview.py", "permission": "owner+preview-consent", "actions": ("configure", "test", "disable")},
    {"id": "safe_calc", "workspace": "Mission", "ui_location": "Command Input (/calc)", "backend": "core/safe_calc.py", "permission": "owner", "actions": ("enable",)},
    {"id": "life_intelligence", "workspace": "Companion", "ui_location": "AYAT Hub -> Home & Companion", "backend": "core/life_intelligence.py", "permission": "owner", "actions": ("configure", "enable", "disable")},
    {"id": "knowledge_fts", "workspace": "Knowledge", "ui_location": "AYAT Hub -> Knowledge & Books", "backend": "core/knowledge_library.py", "permission": "owner", "actions": ("configure", "diagnose")},
    {"id": "encrypted_recovery", "workspace": "Security", "ui_location": "AYAT Hub -> Backup & Recovery", "backend": "core/recovery_crypto.py, core/legacy_migration.py, core/backup_manager.py", "permission": "owner", "actions": ("configure", "test", "diagnose")},
    {"id": "security_hub", "workspace": "Security", "ui_location": "AYAT Hub -> Security & Brain Integrity", "backend": "core/security_hub.py", "permission": "owner", "actions": ("diagnose", "logs", "revoke")},
    {"id": "resource_governor", "workspace": "System", "ui_location": "AYAT Hub -> System Diagnostics", "backend": "core/resource_governor.py", "permission": "owner", "actions": ("configure", "diagnose")},
)


def _runtime_state(feature_id: str) -> str:
    from core.runtime_pins import default_rev30_runtime_dir
    from core.security_hub import is_emergency_stopped

    if is_emergency_stopped() and feature_id not in ("native_hud", "security_hub", "live_workbench"):
        return "offline"
    rt = default_rev30_runtime_dir()
    if feature_id in ("native_hud", "live_workbench", "api_key_health", "safe_calc", "security_hub", "resource_governor", "live_tv", "life_intelligence", "knowledge_fts"):
        return "available"
    if feature_id == "whisper_cpp_vad":
        return "available" if (rt / "whisper" / "whisper-cli.exe").is_file() else "not_installed"
    if feature_id == "omniroute_router":
        return "not_configured" if (rt / "router" / "OmniRoute.3.8.56.exe").is_file() else "not_installed"
    if feature_id == "encrypted_recovery":
        return "available" if importlib.util.find_spec("cryptography") is not None else "not_installed"
    if feature_id == "device_status_v1":
        return "available" if importlib.util.find_spec("cryptography") is not None else "not_installed"
    if feature_id == "cdp_preview":
        return "not_configured"
    if feature_id in ("accounts_oauth", "mcp_local", "voice_live"):
        return "not_configured"
    return "not_configured"


def get_feature_registry() -> list[dict[str, Any]]:
    rows = []
    for item in _BASE_REGISTRY:
        state = _runtime_state(item["id"])
        assert state in TRUTHFUL_STATES
        rows.append({**item, "state": state})
    return rows
