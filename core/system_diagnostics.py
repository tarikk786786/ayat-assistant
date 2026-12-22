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

from core.paths import data_dir

BASE_DIR = data_dir()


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
    result = {}
    for label, mod in pkgs.items():
        try:
            result[label] = importlib.util.find_spec(mod) is not None
        except (ImportError, AttributeError, ValueError):
            # find_spec("parent.child") raises if the optional parent is missing.
            result[label] = False
    return result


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


def _check_sqlite_dbs() -> dict[str, Any]:
    import sqlite3
    results: dict[str, str] = {}
    for db in sorted((BASE_DIR / "memory").glob("*.db")):
        try:
            con = sqlite3.connect(str(db), timeout=2.0)
            row = con.execute("PRAGMA integrity_check").fetchone()
            con.close()
            results[db.name] = str(row[0]) if row else "unknown"
        except Exception as exc:
            results[db.name] = f"error: {exc}"
    return results


def _check_ports(ports: tuple[int, ...] = (8000, 8001, 9092)) -> dict[int, bool]:
    import socket
    out: dict[int, bool] = {}
    for pt in ports:
        try:
            with socket.create_connection(("127.0.0.1", pt), timeout=0.3):
                out[pt] = True
        except OSError:
            out[pt] = False
    return out


def run_system_doctor() -> dict[str, Any]:
    """Integrated predictive & runtime System Doctor across core AYAT layers."""
    diag = full_diagnostics()
    dbs = _check_sqlite_dbs()
    ports = _check_ports()
    logs_mb = _dir_size_mb(BASE_DIR / "logs")
    res = diag["resources"]

    warnings: list[str] = []
    if res.get("system_ram_used_pct", 0) > 88:
        warnings.append(f"High system RAM usage ({res['system_ram_used_pct']}%)")
    if res.get("disk_free_gb", 99) < 5:
        warnings.append(f"Low disk space ({res['disk_free_gb']} GB free)")
    if logs_mb > 100:
        warnings.append(f"Logs folder large ({logs_mb} MB)")
    for db_name, status in dbs.items():
        if status.lower() != "ok":
            warnings.append(f"DB {db_name}: {status}")

    ari_status: dict[str, Any] = {}
    try:
        from core.asterisk_bridge import ARI_CLIENT
        ari_status = ARI_CLIENT.get_status()
    except Exception as exc:
        ari_status = {"ari_reachable": False, "error": str(exc)}

    return {
        "status": "WARNING" if warnings else "PASS",
        "warnings": warnings,
        "diagnostics": diag,
        "sqlite_integrity": dbs,
        "logs_mb": logs_mb,
        "ports_open": ports,
        "asterisk_ari": ari_status,
    }
