"""
core/system_diagnostics.py — Real hardware, process-tree RAM/CPU, storage,
audio device, and dependency diagnostics for AYAT.
"""
from __future__ import annotations

import importlib.util
import os
import time
from pathlib import Path
from typing import Any

import psutil

BASE_DIR = Path(__file__).resolve().parent.parent


_SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", "node_modules", ".mypy_cache", ".pytest_cache"}


def _dir_size_mb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = 0
    for root, dirs, files in os.walk(path):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        for f in files:
            try:
                total += (Path(root) / f).stat().st_size
            except OSError:
                pass
    return round(total / (1024 * 1024), 2)


def measure_process_tree() -> dict[str, Any]:
    """Measure actual current process + child process RAM and CPU."""
    proc = psutil.Process(os.getpid())
    procs = [proc] + proc.children(recursive=True)
    rss = 0
    cpu = 0.0
    for p in procs:
        try:
            rss += p.memory_info().rss
            cpu += p.cpu_percent(interval=None)
        except psutil.Error:
            pass
    vm = psutil.virtual_memory()
    disk = psutil.disk_usage(str(BASE_DIR))
    return {
        "pid": proc.pid,
        "process_count": len(procs),
        "app_ram_mb": round(rss / (1024 * 1024), 1),
        "app_cpu_percent": round(cpu, 1),
        "system_ram_used_pct": vm.percent,
        "system_ram_avail_gb": round(vm.available / (1024 ** 3), 2),
        "disk_free_gb": round(disk.free / (1024 ** 3), 2),
        "disk_used_pct": disk.percent,
    }


def check_dependencies() -> dict[str, bool]:
    pkgs = {
        "PyQt6": "PyQt6",
        "google-genai": "google.genai",
        "psutil": "psutil",
        "numpy": "numpy",
        "sounddevice": "sounddevice",
        "Pillow": "PIL",
        "httpx": "httpx",
        "pypdf": "pypdf",
        "ddgs": "ddgs",
        "playwright": "playwright",
        "opencv-python": "cv2",
        "mss": "mss",
        "pyautogui": "pyautogui",
        "pywinauto": "pywinauto",
        "edge-tts": "edge_tts",
        "openwakeword": "openwakeword",
        "faster-whisper": "faster_whisper",
        "mcp": "mcp",
        "pip-audit": "pip_audit",
    }
    return {label: (importlib.util.find_spec(mod) is not None) for label, mod in pkgs.items()}


def audio_devices_summary() -> dict[str, Any]:
    try:
        import sounddevice as sd
        devs = sd.query_devices()
        inputs = [d["name"] for d in devs if d.get("max_input_channels", 0) > 0]
        outputs = [d["name"] for d in devs if d.get("max_output_channels", 0) > 0]
        return {"ok": True, "input_count": len(inputs), "output_count": len(outputs), "inputs": inputs[:6], "outputs": outputs[:6]}
    except Exception as e:
        return {"ok": False, "error": str(e), "inputs": [], "outputs": []}


def storage_report() -> dict[str, Any]:
    return {
        "app_mb": _dir_size_mb(BASE_DIR),
        "models_mb": _dir_size_mb(BASE_DIR / "models"),
        "backups_mb": _dir_size_mb(BASE_DIR / "backups"),
        "memory_mb": _dir_size_mb(BASE_DIR / "memory"),
        "config_mb": _dir_size_mb(BASE_DIR / "config"),
    }


def prune_storage(keep_backups: int = 5) -> dict[str, Any]:
    removed = 0
    bdir = BASE_DIR / "backups"
    if bdir.exists():
        zips = sorted(bdir.glob("ayat-backup-*.zip"), reverse=True)
        for old in zips[max(1, keep_backups):]:
            try:
                old.unlink()
                removed += 1
            except OSError:
                pass
    return {"ok": True, "removed_backups": removed}


def full_diagnostics() -> dict[str, Any]:
    from core.security_hub import verify_brain_integrity
    return {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "resources": measure_process_tree(),
        "storage": storage_report(),
        "audio": audio_devices_summary(),
        "dependencies": check_dependencies(),
        "brain_integrity": verify_brain_integrity(),
    }
