"""Encrypted, reversible migration helper for AYAT_ENCRYPTED_RECOVERY_1 envelopes.

Strips/rejects credentials, tokens, API keys and secret patterns before writing
an encrypted recovery envelope and emits a deterministic rollback receipt.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any

from core.recovery_crypto import MAX_RECORDS, SNAPSHOT_SCHEMA, decrypt_recovery, encrypt_recovery

_SECRET_KEY_RE = re.compile(
    r"(?:api[_-]?key|token|secret|password|passwd|credential|bearer|oauth|cookie|private[_-]?key|session[_-]?id)",
    re.IGNORECASE,
)
_SECRET_VAL_RE = re.compile(
    r"(?:AIza[0-9A-Za-z_-]{20,}|gh[pousr]_[0-9A-Za-z]{20,}|sk-[0-9A-Za-z_-]{20,}|ya29\.[0-9A-Za-z_-]{20,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)"
)


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sanitize_export(raw: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("Export payload must be a dict.")
    records: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    def _accept(rec_type: str, rec_id: str, text: str, extra: dict[str, Any] | None = None) -> None:
        if len(records) >= MAX_RECORDS:
            skipped.append({"reason": "RECORD_LIMIT", "type": rec_type, "id": rec_id})
            return
        clean = str(text or "").strip()[:320]
        if not clean:
            skipped.append({"reason": "EMPTY_TEXT", "type": rec_type, "id": rec_id})
            return
        if _SECRET_VAL_RE.search(clean):
            skipped.append({"reason": "SECRET_PATTERN_REJECTED", "type": rec_type, "id": rec_id})
            return
        cid = re.sub(r"[^A-Za-z0-9_-]", "-", str(rec_id))[:64] or f"mig-{len(records)}"
        entry: dict[str, Any] = {"type": rec_type, "id": f"mig-{cid}", "text": clean, "migrated": True}
        if extra:
            entry.update(extra)
        records.append(entry)

    facts = raw.get("facts")
    if isinstance(facts, dict):
        for k, v in facts.items():
            if _SECRET_KEY_RE.search(str(k)):
                skipped.append({"reason": "SECRET_KEY_REJECTED", "key": str(k)})
                continue
            if isinstance(v, (str, int, float, bool)):
                _accept("note", f"fact-{k}", f"{k}: {v}")

    for i, note in enumerate(raw.get("notes") or []):
        if isinstance(note, str):
            _accept("note", f"note-{i}", note)
        elif isinstance(note, dict):
            _accept("note", str(note.get("id") or f"note-{i}"), str(note.get("text") or note.get("content") or ""))

    for i, rt in enumerate(raw.get("routines") or []):
        if isinstance(rt, dict) and isinstance(rt.get("name"), str):
            _accept("schedule", str(rt.get("id") or f"routine-{i}"), rt["name"], {"enabled": False, "requiresOwnerReview": True})

    snapshot = {"schema": SNAPSHOT_SCHEMA, "records": records}
    digest = _sha256_text(json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False))
    return {"snapshot": snapshot, "sourceDigest": digest, "importedCount": len(records), "skipped": skipped}


def create_encrypted_migration(raw: dict[str, Any], passphrase: str) -> dict[str, Any]:
    sanitized = sanitize_export(raw)
    envelope = encrypt_recovery(sanitized["snapshot"], passphrase)
    receipt = {
        "schema": "AYAT_MIGRATION_ROLLBACK_1",
        "sourceDigest": sanitized["sourceDigest"],
        "recordIds": [r["id"] for r in sanitized["snapshot"]["records"]],
        "importedCount": sanitized["importedCount"],
        "skippedCount": len(sanitized["skipped"]),
        "createdAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    return {"envelope": envelope, "rollbackReceipt": receipt, "skipped": sanitized["skipped"]}


def preview_encrypted_migration(envelope: dict[str, Any], passphrase: str) -> dict[str, Any]:
    snapshot = decrypt_recovery(envelope, passphrase)
    digest = _sha256_text(json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False))
    return {
        "snapshot": snapshot,
        "sourceDigest": digest,
        "recordIds": [r.get("id") for r in snapshot.get("records", [])],
        "count": len(snapshot.get("records", [])),
    }


def plan_rollback(records: list[dict[str, Any]], receipt: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(receipt, dict) or receipt.get("schema") != "AYAT_MIGRATION_ROLLBACK_1" or not isinstance(receipt.get("recordIds"), list):
        raise ValueError("Invalid rollback receipt.")
    ids = set(receipt["recordIds"])
    keep, remove = [], []
    for rec in records:
        if isinstance(rec, dict) and rec.get("id") in ids:
            remove.append(rec["id"])
        else:
            keep.append(rec)
    return {"keep": keep, "remove": remove, "removedCount": len(remove)}
