"""Automated, zero-hallucination feature reconciliation inventory generator for AYAT.

Scans actual files on disk inside ayat-assistant (and optionally AYAT-1 donor docs),
verifies every mapped implementation path exists, and writes:
  - docs/REV34_COMPLETE_RECONCILIATION_MATRIX.json
  - docs/REV34_COMPLETE_RECONCILIATION_MATRIX.md
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

# Complete domain reconciliation table linking requirements to real files & workspaces.
DOMAINS: list[dict[str, Any]] = [
    # INTELLIGENCE
    {"domain": "Intelligence", "feature": "Single authoritative conversation controller", "repo": "ayat-assistant", "files": ["main.py"], "workspace": "System", "ui": "MainWindow / Quantum Reactor", "status": "implemented_verified_offline", "tests": ["tests/test_voice_responsiveness.py"], "blocker": "Valid Gemini API key needed for live session"},
    {"domain": "Intelligence", "feature": "Adaptive multi-provider model routing", "repo": "ayat-assistant", "files": ["core/multi_brain.py", "core/adaptive_intelligence.py", "providers/llm_multibrain.py"], "workspace": "Connections", "ui": "AYAT Hub -> AI Brain", "status": "config_required", "tests": ["tests/test_adaptive_intelligence.py", "tests/test_rev30_omniroute_provider.py"], "blocker": "Owner free-tier API keys required"},
    {"domain": "Intelligence", "feature": "OmniRoute loopback routing compatibility", "repo": "AYAT-1 + ayat-assistant", "files": ["core/multi_brain.py", "core/runtime_pins.py"], "workspace": "Connections", "ui": "Live Workbench -> API & Recovery", "status": "config_required", "tests": ["tests/test_rev30_omniroute_provider.py"], "blocker": "Owner must start OmniRoute and issue client key"},
    {"domain": "Intelligence", "feature": "Deep research & planning agents", "repo": "ayat-assistant", "files": ["actions/dev_agent.py", "actions/web_search.py"], "workspace": "Mission", "ui": "AYAT Hub -> Research & Discovery", "status": "implemented_verified_offline", "tests": ["tests/test_e2e_scenarios.py"], "blocker": "Live provider quota for synthesis"},
    {"domain": "Intelligence", "feature": "Proactive context-aware assistance", "repo": "ayat-assistant", "files": ["core/life_intelligence.py", "actions/proactive.py", "plugins/ayat_life_context.py"], "workspace": "Companion", "ui": "AYAT Hub -> Home & Companion", "status": "implemented_verified_offline", "tests": ["tests/test_life_intelligence.py", "tests/test_life_scenarios_500.py"], "blocker": "Live voice audition pending"},
    {"domain": "Intelligence", "feature": "Controlled self-improvement engine", "repo": "ayat-assistant", "files": ["core/improvement_controller.py", "core/ooda_improver.py", "core/upgrader.py"], "workspace": "System", "ui": "AYAT Hub -> AI Brain & Upgrade Center", "status": "implemented_verified_offline", "tests": ["tests/test_internal_repairs.py"], "blocker": "Owner approval mandatory before code changes"},
    # VOICE
    {"domain": "Voice", "feature": "Indian female voice routing (hi-IN/ur-IN/hinglish/en-IN)", "repo": "AYAT-1 + ayat-assistant", "files": ["core/voice_routing_policy.py", "core/language_policy.py", "core/tts.py"], "workspace": "Companion", "ui": "AYAT Hub -> Voice & Communication", "status": "hardware_dependent", "tests": ["tests/test_native_rev31_unified.py", "tests/test_voice_responsiveness.py"], "blocker": "Zero female Windows SAPI voices installed on host"},
    {"domain": "Voice", "feature": "Whisper.cpp b5907 + Silero VAD 6.2.0 offline STT", "repo": "AYAT-1 + ayat-assistant", "files": ["providers/stt_whisper.py", "core/runtime_pins.py"], "workspace": "Companion", "ui": "Providers Panel (whisper_cpp)", "status": "implemented_verified_offline", "tests": ["tests/test_rev30_whisper_cpp.py"], "blocker": "Physical mic & Hindi/Urdu accent testing pending"},
    {"domain": "Voice", "feature": "Bluetooth recovery & audio device switching", "repo": "AYAT-1 + ayat-assistant", "files": ["core/voice_routing_policy.py", "core/audio_devices.py", "core/audio_resampler.py"], "workspace": "Companion", "ui": "AYAT Hub -> Voice & Communication", "status": "hardware_dependent", "tests": ["tests/test_native_rev31_unified.py", "tests/test_voice_and_perf.py"], "blocker": "Physical Bluetooth headset test required"},
    {"domain": "Voice", "feature": "Wake word, echo control, barge-in & relisten", "repo": "ayat-assistant", "files": ["core/wake_word.py", "core/echo.py", "providers/engine_pipeline.py"], "workspace": "Companion", "ui": "AYAT Hub -> Voice & Communication", "status": "hardware_dependent", "tests": ["tests/test_voice_responsiveness.py", "tests/test_voice_and_perf.py"], "blocker": "Real room acoustic echo & barge-in testing required"},
    # PERSONAL ASSISTANT
    {"domain": "Personal Assistant", "feature": "Email, calendar & OAuth PKCE connectors", "repo": "ayat-assistant", "files": ["core/accounts_hub.py", "core/account_oauth.py"], "workspace": "Connections", "ui": "AYAT Hub -> Connected Accounts", "status": "auth_required", "tests": ["tests/test_connection_management.py"], "blocker": "Real Google/Microsoft OAuth client credentials"},
    {"domain": "Personal Assistant", "feature": "WhatsApp Business & Telegram Bot", "repo": "ayat-assistant", "files": ["actions/send_message.py", "core/connection_settings.py"], "workspace": "Connections", "ui": "AYAT Hub -> Connected Accounts", "status": "auth_required", "tests": ["tests/test_virtual_user_journeys.py"], "blocker": "Owner WABA/Bot tokens; personal WhatsApp stays manual"},
    {"domain": "Personal Assistant", "feature": "Reminders, daily routines & time-aware alerts", "repo": "ayat-assistant", "files": ["actions/reminder.py", "actions/routines.py", "core/nearby_alerts.py", "actions/weather_report.py"], "workspace": "Companion", "ui": "AYAT Hub -> Calendar, Goals & Reminders / Nearby Alerts", "status": "implemented_verified_offline", "tests": ["tests/test_e2e_scenarios.py"], "blocker": "None for local routines"},
    {"domain": "Personal Assistant", "feature": "Travel, flights, docs & safe local calculator", "repo": "AYAT-1 + ayat-assistant", "files": ["actions/flight_finder.py", "actions/file_processor.py", "core/safe_calc.py"], "workspace": "Mission", "ui": "Live Workbench -> Live Events (/calc) & Command Input", "status": "implemented_verified_offline", "tests": ["tests/test_rev30_device_and_ingress.py"], "blocker": "External travel API keys optional"},
    # COMPUTER CONTROL
    {"domain": "Computer Control", "feature": "Browser automation & read-only CDP live preview", "repo": "AYAT-1 + ayat-assistant", "files": ["actions/browser_control.py", "core/cdp_preview.py"], "workspace": "Mission", "ui": "Live Workbench -> Live Preview", "status": "config_required", "tests": ["tests/test_rev30_device_and_ingress.py"], "blocker": "Owner Chrome loopback CDP port & tab target ID"},
    {"domain": "Computer Control", "feature": "Desktop, window, app & file control", "repo": "ayat-assistant", "files": ["actions/desktop.py", "actions/window_control.py", "actions/open_app.py", "actions/file_controller.py", "actions/computer_control.py"], "workspace": "Mission", "ui": "AYAT Hub -> Computer & Browser Permissions", "status": "implemented_verified_offline", "tests": ["tests/test_prod_readiness_regressions.py"], "blocker": "Owner permission toggles"},
    {"domain": "Computer Control", "feature": "Coding helper & GitHub/Vercel integration", "repo": "ayat-assistant", "files": ["actions/code_helper.py", "core/dev_integrations.py"], "workspace": "Connections", "ui": "AYAT Hub -> Tools, MCP & API Hub", "status": "auth_required", "tests": ["tests/test_connection_management.py"], "blocker": "Owner GitHub/Vercel tokens"},
    # MULTIMEDIA
    {"domain": "Multimedia", "feature": "TV mode & legitimate public Live TV streams", "repo": "ayat-assistant", "files": ["core/live_tv.py", "actions/video_player.py", "actions/youtube_video.py"], "workspace": "TV Mode", "ui": "Header Channels / Movies & Entertainment", "status": "implemented_verified_offline", "tests": ["tests/test_live_tv.py"], "blocker": "Real stream playback & rights check by owner"},
    {"domain": "Multimedia", "feature": "Screen understanding & camera integration", "repo": "ayat-assistant", "files": ["actions/screen_processor.py", "core/cameras.py", "core/screenview.py"], "workspace": "System", "ui": "Screen Controls / Computer Permissions", "status": "hardware_dependent", "tests": ["tests/test_internal_repairs.py"], "blocker": "Physical camera consent & vision model quota"},
    # CONNECTIVITY
    {"domain": "Connectivity", "feature": "MCP registry, discovery & staged read-only calls", "repo": "ayat-assistant", "files": ["core/mcp_registry.py", "core/activepieces_gateway.py"], "workspace": "Connections", "ui": "AYAT Hub -> Tools, MCP & API Hub", "status": "config_required", "tests": ["tests/test_remote_mcp_acceptance.py"], "blocker": "Owner trusted MCP server registration"},
    {"domain": "Connectivity", "feature": "Calling & LiveKit / WebRTC companion", "repo": "ayat-assistant", "files": ["core/livekit_calling.py", "core/call_manager.py", "core/telecom_adapters.py"], "workspace": "Connections", "ui": "AYAT Hub -> Calling & Mobile Access", "status": "auth_required", "tests": ["tests/test_livekit_calling.py"], "blocker": "LiveKit service & physical mobile audio"},
    # MULTI-DEVICE
    {"domain": "Multi-Device", "feature": "Ed25519 read-only local device status (ayat.device.v1)", "repo": "AYAT-1 + ayat-assistant", "files": ["core/device_status_v1.py", "dashboard/server.py"], "workspace": "Connections", "ui": "Live Workbench -> Devices & Logs", "status": "implemented_verified_offline", "tests": ["tests/test_rev30_device_and_ingress.py"], "blocker": "Cross-device TLS / Amazfit / mobile SDK pending"},
    {"domain": "Multi-Device", "feature": "Cross-platform OS & IoT adapters (macOS/Linux/Watch/Pi/ESP32)", "repo": "AYAT-1 + ayat-assistant", "files": ["core/platform_support.py"], "workspace": "Connections", "ui": "Feature Registry", "status": "unsupported", "tests": [], "blocker": "Requires dedicated hardware & platform adapters"},
    # MEMORY
    {"domain": "Memory", "feature": "Encrypted recovery (AYAT_ENCRYPTED_RECOVERY_1) & migration", "repo": "AYAT-1 + ayat-assistant", "files": ["core/recovery_crypto.py", "core/legacy_migration.py", "core/backup_manager.py"], "workspace": "Security", "ui": "AYAT Hub -> Backup & Recovery / Live Workbench", "status": "implemented_verified_offline", "tests": ["tests/test_rev30_recovery_crypto.py", "tests/test_native_rev31_unified.py"], "blocker": "None for offline encrypted export/import"},
    {"domain": "Memory", "feature": "Searchable knowledge FTS5 & memory manager", "repo": "ayat-assistant", "files": ["core/knowledge_library.py", "memory/memory_manager.py", "memory/config_manager.py"], "workspace": "Knowledge", "ui": "AYAT Hub -> Knowledge & Books / Memory", "status": "implemented_verified_offline", "tests": ["tests/test_adaptive_intelligence.py"], "blocker": "None"},
    # MONITORING
    {"domain": "Monitoring", "feature": "Unified event bus (ayat.event.v1) & 10-filter Live Workbench", "repo": "AYAT-1 + ayat-assistant", "files": ["core/event_bus.py", "core/feature_registry.py", "gui/live_workbench_panel.py", "core/native_activity.py"], "workspace": "System", "ui": "AYAT Hub -> 17. System Diagnostics -> LIVE WORKBENCH", "status": "implemented_verified_offline", "tests": ["tests/test_rev33_event_bus_and_registry.py", "tests/test_rev32_native_workbench.py"], "blocker": "None"},
    {"domain": "Monitoring", "feature": "Optional mobile FastAPI dashboard", "repo": "ayat-assistant", "files": ["dashboard/server.py"], "workspace": "Connections", "ui": "AYAT Hub -> Calling & Mobile Access", "status": "broken", "tests": [], "blocker": "Split opentelemetry-api (1.44.0 in USER_SITE vs 1.46.2 in uv Python)"},
    # SECURITY & PERFORMANCE
    {"domain": "Security", "feature": "Emergency stop, brain hashes, audit logs & API-key health", "repo": "ayat-assistant", "files": ["core/security_hub.py", "core/api_key_health.py", "core/capability_packs.py"], "workspace": "Security", "ui": "AYAT Hub -> Security & Brain Integrity / Live Workbench", "status": "implemented_verified_offline", "tests": ["tests/test_audit_6_fixes.py", "tests/test_rev32_native_workbench.py"], "blocker": "None"},
    {"domain": "Performance", "feature": "Resource governor & process-vs-system RAM telemetry", "repo": "AYAT-1 + ayat-assistant", "files": ["core/resource_governor.py", "gui/live_workbench_panel.py"], "workspace": "System", "ui": "AYAT Hub -> System Diagnostics / Live Workbench", "status": "implemented_verified_offline", "tests": ["tests/test_settings_and_resources.py", "tests/test_rev33_event_bus_and_registry.py"], "blocker": "None"},
]


def build_inventory(root: Path = ROOT) -> dict[str, Any]:
    missing_refs: list[str] = []
    entries = []
    for item in DOMAINS:
        for f in item["files"] + item["tests"]:
            if not (root / f).is_file():
                missing_refs.append(f"{item['feature']} -> {f}")
        entries.append(item)

    actions = sorted(p.name for p in (root / "actions").glob("*.py"))
    plugins = sorted(p.name for p in (root / "plugins").glob("*.py") if not p.name.startswith("_"))
    providers = sorted(p.name for p in (root / "providers").glob("*.py") if not p.name.startswith("_"))
    counts: dict[str, int] = {}
    for e in entries:
        counts[e["status"]] = counts.get(e["status"], 0) + 1

    return {
        "schema": "ayat.reconciliation.rev34",
        "primary_repo": "tarikk786786/ayat-assistant",
        "donor_repo": "Happyworld786/AYAT-1",
        "disk_inventory": {
            "actions_count": len(actions),
            "plugins_count": len(plugins),
            "providers_count": len(providers),
            "actions": actions,
            "plugins": plugins,
            "providers": providers,
        },
        "domain_entries": len(entries),
        "status_counts": counts,
        "missing_file_refs": missing_refs,
        "entries": entries,
    }


def write_outputs(root: Path = ROOT) -> dict[str, Any]:
    data = build_inventory(root)
    docs = root / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    (docs / "REV34_COMPLETE_RECONCILIATION_MATRIX.json").write_text(
        json.dumps(data, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# AYAT Rev34 — Complete Feature Reconciliation Matrix",
        "",
        f"- **Primary App**: `{data['primary_repo']}` (native Python 3.12 / PyQt6 HUD preserved)",
        f"- **Donor Repo**: `{data['donor_repo']}` (Rev30 / Rev31 capabilities integrated)",
        f"- **On-disk modules scanned**: `{data['disk_inventory']['actions_count']}` actions, `{data['disk_inventory']['plugins_count']}` plugins, `{data['disk_inventory']['providers_count']}` providers",
        f"- **Missing file references**: `{len(data['missing_file_refs'])}`",
        "",
        "## Status Summary",
        "",
    ]
    for st, cnt in sorted(data["status_counts"].items()):
        lines.append(f"- `{st}`: **{cnt}**")
    lines.extend([
        "",
        "## Domain Matrix",
        "",
        "| Domain | Feature | Source | Native UI Location | Status | Known Blocker |",
        "| --- | --- | --- | --- | --- | --- |",
    ])
    for e in data["entries"]:
        lines.append(f"| {e['domain']} | {e['feature']} | {e['repo']} | {e['ui']} | `{e['status']}` | {e['blocker']} |")
    (docs / "REV34_COMPLETE_RECONCILIATION_MATRIX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return data


if __name__ == "__main__":
    res = write_outputs()
    print(json.dumps({"entries": res["domain_entries"], "missing": len(res["missing_file_refs"]), "counts": res["status_counts"]}, indent=2))
