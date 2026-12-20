"""
core/backup_manager.py — Versioned backup, validation, and safe restoration for AYAT.
"""
from __future__ import annotations

import hashlib
import json
import time
import zipfile
from pathlib import Path
from typing import Any

from core.security_hub import audit_event, safe_extract_zip

BASE_DIR = Path(__file__).resolve().parent.parent
BACKUP_DIR = BASE_DIR / "backups"

_BACKUP_SOURCES = (
    "core/prompt.txt",
    "core/upgrader.py",
    "config/permissions.json",
    "config/ayat_personality.json",
    "config/model_upgrades.json",
    "config/upgrade_state.json",
    "config/brain_hashes.json",
    "memory/long_term.json",
    "memory/memory.json",
    "memory/routines.json",
)


def create_backup(label: str = "manual", include_api_keys: bool = False) -> dict[str, Any]:
    """Create a versioned ZIP backup with SHA-256 manifest."""
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    safe_label = "".join(c for c in label if c.isalnum() or c in ("-", "_"))[:24] or "manual"
    zip_path = BACKUP_DIR / f"ayat-backup-{ts}-{safe_label}.zip"

    files_to_pack = list(_BACKUP_SOURCES)
    if include_api_keys:
        files_to_pack.append("config/api_keys.json")

    packed: list[str] = []
    manifest: dict[str, str] = {}
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in files_to_pack:
            src = BASE_DIR / rel
            if src.exists() and src.is_file():
                zf.write(src, arcname=rel)
                manifest[rel] = hashlib.sha256(src.read_bytes()).hexdigest()
                packed.append(rel)
        # Also include local knowledge DB if present
        kb_db = BASE_DIR / "memory" / "knowledge_index.db"
        if kb_db.exists():
            rel = "memory/knowledge_index.db"
            zf.write(kb_db, arcname=rel)
            manifest[rel] = hashlib.sha256(kb_db.read_bytes()).hexdigest()
            packed.append(rel)
        zf.writestr(
            "manifest.json",
            json.dumps({"created_at": ts, "label": safe_label, "files": manifest}, indent=2),
        )

    sha = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    audit_event("backup_create", {"file": zip_path.name, "count": len(packed)})
    return {
        "ok": True,
        "path": str(zip_path),
        "name": zip_path.name,
        "size_kb": round(zip_path.stat().st_size / 1024, 2),
        "files": packed,
        "sha256": sha[:16],
    }


def list_backups() -> list[dict[str, Any]]:
    if not BACKUP_DIR.exists():
        return []
    out = []
    for p in sorted(BACKUP_DIR.glob("ayat-backup-*.zip"), reverse=True):
        out.append({
            "name": p.name,
            "path": str(p),
            "size_kb": round(p.stat().st_size / 1024, 2),
            "modified": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(p.stat().st_mtime)),
        })
    return out


def validate_backup(zip_path: str | Path) -> dict[str, Any]:
    p = Path(zip_path)
    if not p.exists():
        return {"ok": False, "error": "Backup file not found"}
    try:
        with zipfile.ZipFile(p, "r") as zf:
            bad = zf.testzip()
            if bad:
                return {"ok": False, "error": f"Corrupted entry: {bad}"}
            if "manifest.json" not in zf.namelist():
                return {"ok": False, "error": "Missing manifest.json"}
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            for rel, expected in (manifest.get("files") or {}).items():
                actual = hashlib.sha256(zf.read(rel)).hexdigest()
                if actual != expected:
                    return {"ok": False, "error": f"Checksum mismatch for {rel}"}
        return {"ok": True, "files": list((manifest.get("files") or {}).keys())}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def restore_backup(zip_path: str | Path) -> dict[str, Any]:
    v = validate_backup(zip_path)
    if not v.get("ok"):
        return v
    # Safety pre-restore snapshot
    create_backup(label="pre-restore", include_api_keys=False)
    staging = BACKUP_DIR / ".restore_staging"
    extracted = safe_extract_zip(Path(zip_path), staging)
    restored: list[str] = []
    manifest = json.loads( (staging / "manifest.json").read_text(encoding="utf-8") )
    expected_hashes = manifest.get("files") or {}
    for item in extracted:
        rel = item.relative_to(staging)
        rel_str = str(rel).replace("\\", "/")
        if rel_str == "manifest.json":
            continue
        dst = BASE_DIR / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        raw = item.read_bytes()
        dst.write_bytes(raw)
        if rel_str in expected_hashes:
            actual = hashlib.sha256(dst.read_bytes()).hexdigest()
            if actual != expected_hashes[rel_str]:
                return {"ok": False, "verified": False, "error": f"Post-restore checksum mismatch for {rel_str}"}
        restored.append(rel_str)
    import shutil
    shutil.rmtree(staging, ignore_errors=True)
    audit_event("backup_restore", {"file": Path(zip_path).name, "restored": len(restored), "verified": True})
    return {"ok": True, "verified": True, "restored": restored}
