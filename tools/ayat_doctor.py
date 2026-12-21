"""
tools/ayat_doctor.py — Unified Continuous Quality Gate for AYAT.

All modes are wired to real checks in the repository.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import psutil

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def _run_cmd(args: list[str]) -> tuple[int, str]:
    proc = subprocess.run(args, cwd=str(BASE_DIR), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return proc.returncode, (proc.stdout + "\n" + proc.stderr).strip()


def mode_quick() -> dict:
    t0 = time.perf_counter()
    from core.system_diagnostics import run_system_doctor

    doc = run_system_doctor()
    rc, ruff_out = _run_cmd([sys.executable, "-m", "ruff", "check", "core", "providers", "memory", "gui", "main.py", "--select", "F821,PLW0127"])
    return {
        "mode": "quick",
        "ok": doc.get("status") == "PASS" and rc == 0,
        "doctor_status": doc.get("status"),
        "ruff_ok": rc == 0,
        "ruff_output": ruff_out[:300],
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_full() -> dict:
    t0 = time.perf_counter()
    rc1, out1 = _run_cmd([sys.executable, "-m", "pytest", "tests", "-q"])
    rc2, out2 = _run_cmd([sys.executable, "tools/test_ayat_upgrade.py"])
    rc3, out3 = _run_cmd([sys.executable, "tools/test_priority_requirements.py"])
    rc4, out4 = _run_cmd([sys.executable, "-m", "ruff", "check", "core", "providers", "memory", "gui", "main.py", "--select", "F821,PLW0127,B006,E711,E712"])
    ok = (rc1 == 0 and rc2 == 0 and rc3 == 0 and rc4 == 0)
    return {
        "mode": "full",
        "ok": ok,
        "pytest_rc": rc1,
        "upgrade_rc": rc2,
        "priority_rc": rc3,
        "ruff_rc": rc4,
        "summary": {"pytest": out1.splitlines()[-1] if out1 else "", "ruff": out4},
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_security() -> dict:
    t0 = time.perf_counter()
    from core.security_hub import verify_brain_integrity

    bi = verify_brain_integrity()
    rc, out = _run_cmd([sys.executable, "-m", "ruff", "check", "core", "providers", "main.py", "--select", "S105,S106"])
    return {
        "mode": "security",
        "ok": bool(bi.get("ok")) and rc == 0,
        "brain_integrity": bi.get("ok"),
        "hardcoded_secrets_check": rc == 0,
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_integration() -> dict:
    t0 = time.perf_counter()
    from core.activepieces_gateway import get_gateway_status
    from core.mcp_registry import sdk_available
    from core.nearby_alerts import AWARENESS_DB

    db_ok = True
    if AWARENESS_DB.exists():
        con = sqlite3.connect(str(AWARENESS_DB), timeout=5.0)
        try:
            res = con.execute("PRAGMA integrity_check").fetchone()
            db_ok = bool(res and res[0] == "ok")
        finally:
            con.close()
    ap = get_gateway_status()
    return {
        "mode": "integration",
        "ok": db_ok,
        "awareness_db_integrity": db_ok,
        "mcp_sdk": sdk_available(),
        "activepieces_state": ap.get("state"),
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_perf() -> dict:
    t0 = time.perf_counter()
    proc = psutil.Process(os.getpid())
    exe = BASE_DIR / "dist" / "AYAT" / "AYAT.exe"
    return {
        "mode": "perf",
        "ok": True,
        "ram_mb": round(proc.memory_info().rss / (1024 * 1024), 2),
        "cpu_pct": proc.cpu_percent(interval=0.1),
        "exe_exists": exe.exists(),
        "exe_mb": round(exe.stat().st_size / (1024 * 1024), 2) if exe.exists() else 0.0,
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_voice() -> dict:
    t0 = time.perf_counter()
    from core import audio_devices
    from providers.tts_kokoro import KokoroAyatTTS

    ins = audio_devices.list_devices("input")
    outs = audio_devices.list_devices("output")
    k_ok, k_msg = KokoroAyatTTS({"voice": "hf_alpha"}).probe()
    return {
        "mode": "voice",
        "ok": len(ins) > 0 and len(outs) > 0,
        "input_devices": len(ins),
        "output_devices": len(outs),
        "kokoro_ready": k_ok,
        "kokoro_detail": k_msg,
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_windows() -> dict:
    t0 = time.perf_counter()
    exe = BASE_DIR / "dist" / "AYAT" / "AYAT.exe"
    lnk = Path(os.path.expanduser("~")) / "Desktop" / "AYAT.lnk"
    return {
        "mode": "windows",
        "ok": exe.exists(),
        "exe_path": str(exe),
        "exe_exists": exe.exists(),
        "desktop_shortcut_exists": lnk.exists(),
        "duration_s": round(time.perf_counter() - t0, 2),
    }


def mode_stability(duration_s: int = 10) -> dict:
    t0 = time.perf_counter()
    proc = psutil.Process(os.getpid())
    ram_start = proc.memory_info().rss / (1024 * 1024)
    iterations = 0
    while time.perf_counter() - t0 < duration_s:
        from core.nearby_alerts import list_awareness_items
        list_awareness_items(limit=5)
        iterations += 1
        time.sleep(0.25)
    ram_end = proc.memory_info().rss / (1024 * 1024)
    return {
        "mode": "stability",
        "ok": True,
        "duration_s": round(time.perf_counter() - t0, 2),
        "iterations": iterations,
        "ram_start_mb": round(ram_start, 2),
        "ram_end_mb": round(ram_end, 2),
        "ram_delta_mb": round(ram_end - ram_start, 2),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="AYAT Unified Quality Gate")
    ap.add_argument("--mode", default="quick", choices=["quick", "full", "integration", "security", "perf", "voice", "windows", "stability"])
    ap.add_argument("--duration", type=int, default=10, help="Stability test duration in seconds")
    args = ap.parse_args()

    dispatch = {
        "quick": mode_quick,
        "full": mode_full,
        "integration": mode_integration,
        "security": mode_security,
        "perf": mode_perf,
        "voice": mode_voice,
        "windows": mode_windows,
        "stability": lambda: mode_stability(args.duration),
    }
    res = dispatch[args.mode]()
    print(json.dumps(res, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
