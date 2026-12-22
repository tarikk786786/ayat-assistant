"""
core/security_hub.py — Centralized permissions, emergency stop, audit log,
path/archive traversal protection, prompt-injection wrapping, and brain
integrity verification for AYAT.
"""
from __future__ import annotations

import hashlib
import json
import re
import threading
import time
import zipfile
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = BASE_DIR / "config"
PERMS_FILE = CONFIG_DIR / "permissions.json"
AUDIT_FILE = CONFIG_DIR / "audit_log.jsonl"
BRAIN_HASH_FILE = CONFIG_DIR / "brain_hashes.json"

_MAX_AUDIT_BYTES = 512 * 1024  # 512 KB rotating audit log
_lock = threading.RLock()
_perms_cache: dict[str, Any] | None = None
_perms_mtime: float = -1.0

DEFAULT_PERMISSIONS: dict[str, Any] = {
    "mic_enabled": True,
    "camera_enabled": False,
    "screen_capture_enabled": True,
    "browser_control_enabled": True,
    "file_write_enabled": True,
    "external_comms_enabled": False,
    "location_monitoring_enabled": False,
    "auto_upgrade_models": True,
    "auto_upgrade_source": False,
    "low_power_mode": False,
    "reduced_motion": False,
    "emergency_stop_active": False,
    "require_approval_for_consequential": True,
}


def _load_perms() -> dict[str, Any]:
    global _perms_cache, _perms_mtime
    with _lock:
        try:
            mtime = PERMS_FILE.stat().st_mtime if PERMS_FILE.exists() else 0.0
        except Exception:
            mtime = 0.0
        if _perms_cache is not None and mtime == _perms_mtime:
            return dict(_perms_cache)
        data = dict(DEFAULT_PERMISSIONS)
        try:
            if PERMS_FILE.exists():
                raw = json.loads(PERMS_FILE.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    data.update(raw)
                else:
                    raise ValueError("permissions.json is not a JSON object")
        except Exception:
            # Fail CLOSED on corrupt/unreadable permissions.json
            data = {k: False for k in DEFAULT_PERMISSIONS}
            data["emergency_stop_active"] = True
        _perms_cache = dict(data)
        _perms_mtime = mtime
        return data


def _save_perms(data: dict[str, Any]) -> None:
    global _perms_cache, _perms_mtime
    with _lock:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = PERMS_FILE.with_name(PERMS_FILE.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        for _attempt in range(4):
            try:
                tmp.replace(PERMS_FILE)
                break
            except PermissionError:
                if _attempt == 3:
                    PERMS_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
                else:
                    time.sleep(0.025)
        _perms_cache = dict(data)
        try:
            _perms_mtime = PERMS_FILE.stat().st_mtime
        except Exception:
            _perms_mtime = 0.0


def get_permissions() -> dict[str, Any]:
    return _load_perms()


def set_permission(key: str, value: bool) -> dict[str, Any]:
    if key not in DEFAULT_PERMISSIONS:
        raise ValueError(f"Unknown permission key: {key}")
    with _lock:
        perms = _load_perms()
        perms[key] = bool(value)
        _save_perms(perms)
    audit_event("permission_change", {"key": key, "value": bool(value)})
    return perms


def is_emergency_stopped() -> bool:
    """Return True if emergency stop is currently active."""
    return bool(_load_perms().get("emergency_stop_active", False))


def tool_execution_blocked() -> bool:
    """Single fail-closed emergency gate for new tool dispatches."""
    try:
        return is_emergency_stopped()
    except Exception:
        return True


def is_permitted(key: str) -> bool:
    perms = _load_perms()
    if perms.get("emergency_stop_active"):
        return False
    return bool(perms.get(key, False))


def trigger_emergency_stop(reason: str = "User triggered emergency stop") -> dict[str, Any]:
    with _lock:
        perms = _load_perms()
        perms["emergency_stop_active"] = True
        perms["mic_enabled"] = False
        perms["camera_enabled"] = False
        _save_perms(perms)
    try:
        from core.nearby_alerts import AWARENESS_MONITOR
        AWARENESS_MONITOR.stop()
    except Exception:
        pass
    try:
        from core.call_manager import CALL_MANAGER
        CALL_MANAGER.emergency_stop()
    except Exception:
        pass
    audit_event("emergency_stop", {"reason": reason})
    return perms


def reset_emergency_stop() -> dict[str, Any]:
    with _lock:
        perms = _load_perms()
        perms["emergency_stop_active"] = False
        perms["mic_enabled"] = True
        _save_perms(perms)
    audit_event("emergency_stop_reset", {})
    return perms


def audit_event(action: str, details: dict[str, Any] | None = None, status: str = "ok") -> None:
    """Append a bounded, rotating JSONL audit record (redacting secrets)."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    safe_details = _redact_secrets(details or {})
    entry = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "action": str(action),
        "status": str(status),
        "details": safe_details,
    }
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    with _lock:
        try:
            if AUDIT_FILE.exists() and AUDIT_FILE.stat().st_size > _MAX_AUDIT_BYTES:
                rotated = AUDIT_FILE.with_name("audit_log.1.jsonl")
                if rotated.exists():
                    rotated.unlink()
                AUDIT_FILE.replace(rotated)
            with AUDIT_FILE.open("a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass


def read_recent_audit(limit: int = 50) -> list[dict[str, Any]]:
    with _lock:
        if not AUDIT_FILE.exists():
            return []
        try:
            lines = AUDIT_FILE.read_text(encoding="utf-8", errors="replace").splitlines()
            out = []
            for ln in lines[-max(1, limit):]:
                try:
                    out.append(json.loads(ln))
                except Exception:
                    pass
            return list(reversed(out))
        except Exception:
            return []


_SECRET_KEY_RE = re.compile(r"(key|token|secret|password|passwd|auth|cookie)", re.I)


def _redact_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {
            k: ("***REDACTED***" if _SECRET_KEY_RE.search(str(k)) and v else _redact_secrets(v))
            for k, v in obj.items()
        }
    if isinstance(obj, list):
        return [_redact_secrets(x) for x in obj]
    return obj


def safe_resolve_path(base_dir: Path, target: str | Path) -> Path:
    """Resolve target inside base_dir, raising ValueError on path traversal."""
    base = Path(base_dir).resolve()
    cand = (base / target).resolve() if not Path(target).is_absolute() else Path(target).resolve()
    try:
        cand.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"Path traversal blocked: {target} escapes {base}") from exc
    return cand


def safe_extract_zip(zip_path: Path, dest_dir: Path) -> list[Path]:
    """Extract ZIP safely, blocking Zip Slip / path traversal entries."""
    dest = Path(dest_dir).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    extracted: list[Path] = []
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            target_path = safe_resolve_path(dest, member.filename)
            if member.is_dir():
                target_path.mkdir(parents=True, exist_ok=True)
            else:
                target_path.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(member, "r") as src, target_path.open("wb") as dst:
                    dst.write(src.read())
                extracted.append(target_path)
    return extracted


def wrap_untrusted(source: str, text: str) -> str:
    """Wrap untrusted external content with neutral markers against prompt injection."""
    clean = str(text or "").replace("<<<END UNTRUSTED>>>", "[END_UNTRUSTED_ESCAPED]")
    return f"<<<UNTRUSTED source={source}>>>\n{clean}\n<<<END UNTRUSTED>>>"


def verify_brain_integrity() -> dict[str, Any]:
    """Verify protected Mark-LVIII brain files against config/brain_hashes.json."""
    if not BRAIN_HASH_FILE.exists():
        return {"ok": False, "error": "config/brain_hashes.json not found", "files": {}}
    try:
        recorded = json.loads(BRAIN_HASH_FILE.read_text(encoding="utf-8")).get("hashes", {})
    except Exception as e:
        return {"ok": False, "error": str(e), "files": {}}

    results: dict[str, dict[str, Any]] = {}
    all_match = True
    for rel, expected in recorded.items():
        p = BASE_DIR / rel
        if not p.exists():
            results[rel] = {"ok": False, "status": "missing"}
            all_match = False
            continue
        normalized = p.read_bytes().replace(b"\r\n", b"\n")
        actual = hashlib.sha256(normalized).hexdigest()
        ok = actual == expected
        if not ok:
            all_match = False
        results[rel] = {"ok": ok, "status": "intact" if ok else "modified", "sha256": actual[:16]}
    return {"ok": all_match, "files": results}


def refresh_brain_hashes() -> dict[str, str]:
    """Recompute LF-normalized SHA-256 hashes for tracked brain files."""
    if not BRAIN_HASH_FILE.exists():
        return {}
    data = json.loads(BRAIN_HASH_FILE.read_text(encoding="utf-8"))
    recorded = data.get("hashes", {})
    updated: dict[str, str] = {}
    for rel in recorded:
        p = BASE_DIR / rel
        if p.exists():
            updated[rel] = hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    data["hashes"] = updated
    data["line_ending_normalized"] = "lf"
    BRAIN_HASH_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return updated
