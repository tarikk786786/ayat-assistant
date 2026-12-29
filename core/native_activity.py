"""Live activity, automation, device & capability snapshot for native AYAT Hub."""
from __future__ import annotations

from typing import Any


def get_native_activity_snapshot() -> dict[str, Any]:
    """Read-only unified snapshot (zero network, zero mutation, zero secrets)."""
    from core.capability_packs import capability_summary
    from core.device_status_v1 import DEVICE_STATUS_HUB
    from core.security_hub import verify_brain_integrity

    cap = capability_summary()
    brain = verify_brain_integrity()
    devices = DEVICE_STATUS_HUB.list_sessions()

    from core.runtime_pins import default_rev30_runtime_dir

    rt_dir = default_rev30_runtime_dir()
    whisper_staged = (rt_dir / "whisper" / "whisper-cli.exe").is_file()
    vad_staged = (rt_dir / "models" / "ggml-silero-v6.2.0.bin").is_file()
    omni_staged = (rt_dir / "router" / "OmniRoute.3.8.56.exe").is_file()

    return {
        "schema": "ayat.native.activity.rev31",
        "primary_app": cap["primary_app"],
        "emergency_stopped": cap["emergency_stopped"],
        "brain_integrity_ok": bool(brain.get("ok")),
        "pack_count": len(cap["packs"]),
        "paired_status_devices": len(devices),
        "devices": devices,
        "staged_runtimes": {
            "whisper_cpp": whisper_staged,
            "silero_vad": vad_staged,
            "omniroute": omni_staged,
        },
        "packs": cap["packs"],
    }
