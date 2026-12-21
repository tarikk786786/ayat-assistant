"""
core/resource_governor.py — Lightweight resource governor for AYAT.

Separates total/available SYSTEM RAM & CPU from AYAT process-tree RAM & CPU.
Targets Intel Core i5 3rd gen / 8 GB RAM / 1 GB GPU Windows PCs.
Never terminates unrelated user applications.
"""
from __future__ import annotations

import os
import threading
import time
from typing import Any

import psutil

MODES = ("ultra_low_power", "lightweight", "balanced", "performance", "auto", "normal", "low_power", "critical_memory")


_sample_lock = threading.Lock()
_previous_cpu: dict[tuple[int, float], tuple[float, float]] = {}


def _ayat_process_tree_usage() -> tuple[float, float, int]:
    """Return (ram_mb, cpu_pct, process_count) for AYAT and its child processes."""
    try:
        with _sample_lock:
            root = psutil.Process(os.getpid())
            procs = [root] + root.children(recursive=True)
            ram_bytes, cpu_sum = 0, 0.0
            now = time.monotonic()
            current = {}
            for p in procs:
                try:
                    ram_bytes += p.memory_info().rss
                    key = (p.pid, p.create_time())
                    times = p.cpu_times()
                    total = times.user + times.system
                    prior = _previous_cpu.get(key)
                    if prior and now - prior[0] >= 0.01:
                        cpu_sum += max(0.0, (total - prior[1]) / (now - prior[0]) * 100)
                    current[key] = (now, total)
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            _previous_cpu.clear()
            _previous_cpu.update(current)
            return round(ram_bytes / (1024 * 1024), 2), round(cpu_sum, 1), len(current)
    except Exception:
        return 0.0, 0.0, 0


def get_resource_snapshot() -> dict[str, Any]:
    vm = psutil.virtual_memory()
    cpu = psutil.cpu_percent(interval=0.05)
    app_ram_mb, app_cpu_pct, proc_cnt = _ayat_process_tree_usage()
    return {
        "system_ram_total_gb": round(float(vm.total) / (1024 ** 3), 2),
        "system_ram_avail_gb": round(float(vm.available) / (1024 ** 3), 2),
        "system_ram_used_pct": round(float(vm.percent), 1),
        "system_cpu_pct": round(float(cpu), 1),
        "ayat_ram_mb": app_ram_mb,
        "ayat_cpu_pct": app_cpu_pct,
        "ayat_process_count": proc_cnt,
        "background_threads": threading.active_count(),
        # Backward-compatible keys
        "ram_used_pct": round(float(vm.percent), 1),
        "ram_avail_gb": round(float(vm.available) / (1024 ** 3), 2),
        "cpu_pct": round(float(cpu), 1),
    }


def determine_resource_mode(snapshot: dict[str, Any] | None = None) -> str:
    snap = snapshot or get_resource_snapshot()
    ram = float(snap.get("system_ram_used_pct", snap.get("ram_used_pct", 0.0)))
    cpu = float(snap.get("system_cpu_pct", snap.get("cpu_pct", 0.0)))
    if ram >= 92.0:
        return "ultra_low_power"
    if ram >= 85.0 or cpu >= 80.0 or (0 < float(snap.get("system_ram_total_gb", 0)) <= 8.5):
        return "lightweight"
    if ram >= 75.0 or cpu >= 60.0:
        return "balanced"
    return "performance"


def get_resource_policy(mode: str | None = None, *, snapshot: dict[str, Any] | None = None) -> dict[str, Any]:
    snap = snapshot if snapshot is not None else get_resource_snapshot()
    raw_mode = (mode or "auto").strip().lower()
    if raw_mode == "auto" or raw_mode not in MODES:
        m = determine_resource_mode(snap)
    else:
        aliases = {"normal": "performance", "low_power": "lightweight", "critical_memory": "ultra_low_power"}
        m = aliases.get(raw_mode, raw_mode)
    policies = {
        "performance": {"animation_fps": 30, "awareness_interval_sec": 900, "camera_enabled": True, "max_workers": 6},
        "balanced": {"animation_fps": 20, "awareness_interval_sec": 1200, "camera_enabled": True, "max_workers": 4},
        "lightweight": {"animation_fps": 12, "awareness_interval_sec": 1800, "camera_enabled": False, "max_workers": 2},
        "ultra_low_power": {"animation_fps": 8, "awareness_interval_sec": 3600, "camera_enabled": False, "max_workers": 2},
    }
    return {"mode": m, "snapshot": snap, "policy": policies[m]}
