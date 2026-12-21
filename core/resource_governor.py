"""
core/resource_governor.py — Lightweight resource governor for AYAT.

Targets Intel Core i5 3rd gen / 8 GB RAM / 1 GB GPU Windows PCs.
Never terminates unrelated user applications.
"""
from __future__ import annotations

from typing import Any

import psutil

MODES = ("normal", "balanced", "low_power", "critical_memory")


def get_resource_snapshot() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    cpu = psutil.cpu_percent(interval=0.05)
    return {
        "ram_used_pct": round(float(vm.percent), 1),
        "ram_avail_gb": round(float(vm.available) / (1024 ** 3), 2),
        "cpu_pct": round(float(cpu), 1),
    }


def determine_resource_mode(snapshot: dict[str, Any] | None = None) -> str:
    snap = snapshot or get_resource_snapshot()
    ram = float(snap.get("ram_used_pct", 0.0))
    cpu = float(snap.get("cpu_pct", 0.0))
    if ram >= 92.0:
        return "critical_memory"
    if ram >= 85.0 or cpu >= 80.0:
        return "low_power"
    if ram >= 75.0 or cpu >= 60.0:
        return "balanced"
    return "normal"


def get_resource_policy(mode: str | None = None) -> dict[str, Any]:
    snap = get_resource_snapshot()
    m = mode if mode in MODES else determine_resource_mode(snap)
    policies = {
        "normal": {"animation_fps": 30, "awareness_interval_sec": 900, "camera_enabled": True},
        "balanced": {"animation_fps": 20, "awareness_interval_sec": 1200, "camera_enabled": True},
        "low_power": {"animation_fps": 12, "awareness_interval_sec": 1800, "camera_enabled": False},
        "critical_memory": {"animation_fps": 8, "awareness_interval_sec": 3600, "camera_enabled": False},
    }
    return {"mode": m, "snapshot": snap, "policy": policies[m]}
