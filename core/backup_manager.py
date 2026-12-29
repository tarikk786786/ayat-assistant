"""Versioned, manifest-checked backups of AYAT data. No executable restoration."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import threading
import time
import uuid
import zipfile
from contextlib import closing
from pathlib import Path
from typing import Any

from core.paths import data_dir
from core.security_hub import audit_event, safe_resolve_path

BASE_DIR = data_dir()
BACKUP_DIR = BASE_DIR / "backups"
_LOCK = threading.RLock()
_BACKUP_SOURCES = (
    "config/permissions.json", "config/ayat_personality.json",
    "config/model_upgrades.json", "config/upgrade_state.json",
    "config/mcp_registry.json", "config/nearby_alerts.json",
    "config/call_policy.json", "config/improvement_controller.json",
    "memory/long_term.json", "memory/memory.json", "memory/routines.json",
    "memory/life_context.db", "memory/knowledge_index.db", "memory/awareness.db",
    "memory/api_registry.db",
)
# Historical archives included these, but they are not restorable user state.
_LEGACY_CODE = {"core/prompt.txt", "core/upgrader.py", "config/brain_hashes.json"}
_ALLOWED = set(_BACKUP_SOURCES) | _LEGACY_CODE | {"config/api_keys.json"}
_MAX_BYTES = 512 * 1024 * 1024


def _hash_stream(stream):
    h = hashlib.sha256()
    for chunk in iter(lambda: stream.read(65536), b""):
        h.update(chunk)
    return h.hexdigest()


def _snapshot(src: Path, dst: Path):
    if src.suffix == ".db":
        with closing(sqlite3.connect(src.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as conn:
            with closing(sqlite3.connect(str(dst), timeout=2)) as target:
                conn.backup(target)
    else:
        shutil.copyfile(src, dst)


def create_backup(label: str = "manual", include_api_keys: bool = False) -> dict[str, Any]:
    """Snapshot SQLite and hash the exact archived bytes; publish only complete ZIPs."""
    with _LOCK:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%d-%H%M%S")
        safe_label = "".join(c for c in label if c.isalnum() or c in "-_")[:24] or "manual"
        zip_path = BACKUP_DIR / f"ayat-backup-{ts}-{safe_label}-{uuid.uuid4().hex[:8]}.zip"
        manifest = {}
        total = 0
        try:
            with tempfile.TemporaryDirectory(prefix=".snapshot-", dir=BACKUP_DIR) as folder:
                stage = Path(folder)
                building = stage / "backup.zip"
                with zipfile.ZipFile(building, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                    for index, rel in enumerate((*_BACKUP_SOURCES, *(("config/api_keys.json",) if include_api_keys else ()))):
                        src = safe_resolve_path(BASE_DIR, rel)
                        if not src.is_file():
                            continue
                        frozen = stage / f"data-{index}"
                        _snapshot(src, frozen)
                        total += frozen.stat().st_size
                        if total > _MAX_BYTES:
                            raise ValueError("Backup exceeds 512 MiB safety limit")
                        with frozen.open("rb") as f:
                            manifest[rel] = _hash_stream(f)
                        zf.write(frozen, arcname=rel)
                        frozen.unlink()
                    zf.writestr("manifest.json", json.dumps({"created_at": ts, "label": safe_label, "files": manifest}, indent=2))
                os.replace(building, zip_path)
            with zip_path.open("rb") as f:
                sha = _hash_stream(f)
        except Exception as exc:
            return {"ok": False, "error": f"Backup failed: {type(exc).__name__}: {exc}"}
        audit_event("backup_create", {"file": zip_path.name, "count": len(manifest)})
        return {"ok": True, "path": str(zip_path), "name": zip_path.name,
                "size_kb": round(zip_path.stat().st_size / 1024, 2), "files": list(manifest), "sha256": sha[:16]}


def list_backups() -> list[dict[str, Any]]:
    if not BACKUP_DIR.exists():
        return []
    return [{"name": p.name, "path": str(p), "size_kb": round(p.stat().st_size / 1024, 2),
             "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(p.stat().st_mtime))}
            for p in sorted(BACKUP_DIR.glob("ayat-backup-*.zip"), reverse=True) if p.is_file()]


def _validate(zf: zipfile.ZipFile) -> dict:
    members = zf.infolist()
    names = [m.filename for m in members]
    if len(names) != len(set(n.casefold() for n in names)):
        raise ValueError("Duplicate archive entries")
    if sum(m.file_size for m in members) > _MAX_BYTES:
        raise ValueError("Backup exceeds safety limit")
    if "manifest.json" not in names or zf.getinfo("manifest.json").file_size > 65536:
        raise ValueError("Missing or oversized manifest")
    manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
    files = manifest.get("files")
    if not isinstance(files, dict) or set(names) != set(files) | {"manifest.json"}:
        raise ValueError("Archive entries do not match manifest")
    if not set(files).issubset(_ALLOWED):
        raise ValueError("Unexpected backup path")
    for rel, expected in files.items():
        with zf.open(rel) as f:
            if _hash_stream(f) != expected:
                raise ValueError(f"Checksum mismatch for {rel}")
    return files


def validate_backup(zip_path: str | Path) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(zip_path) as zf:
            files = _validate(zf)
        return {"ok": True, "files": list(files)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def restore_backup(zip_path: str | Path, *, include_api_keys: bool = False) -> dict[str, Any]:
    """Restore only declared data, never source code or integrity hashes.

    SQLite files are restored via its backup API instead of replacing a live DB.
    Security permissions and credentials require explicit local reconfiguration.
    """
    with _LOCK:
        try:
            with zipfile.ZipFile(zip_path) as zf:
                files = _validate(zf)
                skipped = sorted(set(files) & (_LEGACY_CODE | {"config/permissions.json"} |
                                               (set() if include_api_keys else {"config/api_keys.json"})))
                prior = create_backup("pre-restore", include_api_keys=include_api_keys)
                if not prior.get("ok"):
                    return {"ok": False, "error": "Pre-restore snapshot failed"}
                restored = []
                with tempfile.TemporaryDirectory(prefix=".restore-", dir=BACKUP_DIR) as folder:
                    for i, rel in enumerate(files):
                        if rel in skipped:
                            continue
                        dst = safe_resolve_path(BASE_DIR, rel)
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        temp = Path(folder) / f"item-{i}"
                        with zf.open(rel) as src, temp.open("wb") as out:
                            shutil.copyfileobj(src, out)
                        if dst.suffix == ".db":
                            with closing(sqlite3.connect(temp.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)) as source:
                                with closing(sqlite3.connect(str(dst), timeout=2)) as target:
                                    source.backup(target)
                        else:
                            os.replace(temp, dst)
                        restored.append(rel)
                audit_event("backup_restore", {"file": Path(zip_path).name, "restored": len(restored)})
                return {"ok": True, "verified": True, "restored": restored, "skipped": skipped,
                        "pre_restore_backup": prior["path"]}
        except Exception as exc:
            return {"ok": False, "verified": False, "error": str(exc),
                    "note": "Restore may be partial; use the pre-restore snapshot to recover."}


def create_encrypted_recovery(
    records: list[dict[str, Any]],
    passphrase: str,
    *,
    label: str = "recovery",
) -> dict[str, Any]:
    """Export up to 100 bounded workspace records using AYAT_ENCRYPTED_RECOVERY_1."""
    from core.recovery_crypto import SNAPSHOT_SCHEMA, encrypt_recovery

    snapshot = {
        "schema": SNAPSHOT_SCHEMA,
        "label": str(label or "recovery")[:48],
        "records": list(records),
    }
    try:
        envelope = encrypt_recovery(snapshot, passphrase)
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y%m%d-%H%M%S")
        safe_label = "".join(c for c in label if c.isalnum() or c in "-_")[:24] or "recovery"
        out_path = BACKUP_DIR / f"ayat-recovery-{ts}-{safe_label}-{uuid.uuid4().hex[:8]}.ayatenc.json"
        tmp_path = out_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
        os.replace(tmp_path, out_path)
        audit_event("encrypted_recovery_export", {"file": out_path.name, "records": len(snapshot["records"])})
        return {"ok": True, "path": str(out_path), "name": out_path.name, "format": envelope["format"], "records": len(snapshot["records"])}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def open_encrypted_recovery(path_or_envelope: str | Path | dict[str, Any], passphrase: str) -> dict[str, Any]:
    """Authenticate and decrypt an AYAT_ENCRYPTED_RECOVERY_1 file or envelope object."""
    from core.recovery_crypto import decrypt_recovery

    try:
        if isinstance(path_or_envelope, dict):
            envelope = path_or_envelope
        else:
            p = Path(path_or_envelope)
            envelope = json.loads(p.read_text(encoding="utf-8"))
        snapshot = decrypt_recovery(envelope, passphrase)
        audit_event("encrypted_recovery_open", {"records": len(snapshot.get("records", []))})
        return {"ok": True, "snapshot": snapshot}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
