"""
core/ooda_improver.py — Controlled OODA self-improvement loop for AYAT.
Observe -> Orient -> Decide -> Act (with backup, brain integrity check, and rollback).
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from core.backup_manager import create_backup, restore_backup
from core.security_hub import audit_event, read_recent_audit, verify_brain_integrity
from core.upgrader import check_upstream_updates, discover_and_upgrade_models

BASE_DIR = Path(__file__).resolve().parent.parent
HISTORY_FILE = BASE_DIR / "config" / "improvement_history.json"


def _load_history() -> list[dict[str, Any]]:
    try:
        if HISTORY_FILE.exists():
            data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []


def _record(entry: dict[str, Any]) -> None:
    hist = _load_history()
    hist.insert(0, entry)
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(hist[:50], indent=2), encoding="utf-8")


def get_history() -> list[dict[str, Any]]:
    return _load_history()


def run_ooda_cycle(apply_model_upgrade: bool = True) -> dict[str, Any]:
    """Run Observe -> Orient -> Decide -> Act safely without touching protected brain files."""
    # 1. Observe
    brain = verify_brain_integrity()
    recent_errors = [e for e in read_recent_audit(30) if e.get("status") != "ok"]

    # 2. Orient
    upstream = check_upstream_updates(force=True)
    pip_audit_avail = importlib.util.find_spec("pip_audit") is not None
    vuln_summary = "pip-audit not installed"
    if pip_audit_avail:
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "pip_audit", "--format", "json"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            vuln_summary = f"pip-audit exit={proc.returncode}"
        except Exception as e:
            vuln_summary = f"pip-audit failed: {e}"

    # 3. Decide
    actions_taken: list[str] = []
    backup_info = None
    model_res = None

    if apply_model_upgrade:
        backup_info = create_backup(label="pre-ooda")
        model_res = discover_and_upgrade_models()
        actions_taken.append(model_res.get("message", "model check"))

    # 4. Act & Verify health
    brain_after = verify_brain_integrity()
    rolled_back = False
    if brain.get("ok") and not brain_after.get("ok") and backup_info and backup_info.get("ok"):
        restore_backup(backup_info["path"])
        rolled_back = True

    report = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "brain_intact": brain_after.get("ok", False),
        "recent_audit_errors": len(recent_errors),
        "upstream_update_available": upstream.get("update_available", False),
        "upstream_message": upstream.get("message", ""),
        "vulnerability_scan": vuln_summary,
        "actions_taken": actions_taken,
        "rolled_back": rolled_back,
    }
    _record(report)
    audit_event("ooda_cycle", {"brain_intact": report["brain_intact"], "rolled_back": rolled_back})
    return report
