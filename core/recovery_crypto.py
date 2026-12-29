"""Cross-compatible encrypted workspace recovery envelope (AYAT_ENCRYPTED_RECOVERY_1).

Wire-compatible with AYAT-Rev30-Windows-x64 `virtual/recovery-crypto.mjs`:
  - KDF: PBKDF2-HMAC-SHA-256, 600,000 iterations, 16-byte random salt
  - Cipher: AES-256-GCM, 12-byte random IV, 128-bit auth tag
  - AAD: canonical compact UTF-8 JSON of [format, kdf, iterations, cipher, salt, iv]
  - Limits: passphrase 12-256 chars, max 100 records, max 96 KiB plaintext, 140 KiB envelope
  - Never persists or logs passphrases or derived keys.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
from typing import Any

FORMAT = "AYAT_ENCRYPTED_RECOVERY_1"
SNAPSHOT_SCHEMA = "AYAT_WORKSPACE_RECOVERY_1"
KDF = "PBKDF2-SHA256"
CIPHER = "AES-256-GCM"
ITERATIONS = 600_000
MAX_PLAINTEXT_BYTES = 96 * 1024
MAX_RECORDS = 100
MAX_ENVELOPE_CHARS = 140 * 1024
_FIELDS = ("format", "kdf", "iterations", "cipher", "salt", "iv", "ciphertext")
_B64URL_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(value: Any, min_len: int, max_len: int | None = None) -> bytes:
    limit = min_len if max_len is None else max_len
    if (
        not isinstance(value, str)
        or not value
        or len(value) > math.ceil(limit * 4 / 3)
        or not _B64URL_RE.match(value)
    ):
        raise ValueError("Invalid encrypted recovery format.")
    pad = "=" * ((4 - (len(value) % 4)) % 4)
    try:
        raw = base64.urlsafe_b64decode(value + pad)
    except Exception as exc:
        raise ValueError("Invalid encrypted recovery format.") from exc
    if not (min_len <= len(raw) <= limit) or _b64url_encode(raw) != value:
        raise ValueError("Invalid encrypted recovery format.")
    return raw


def _pass_bytes(passphrase: str) -> bytearray:
    if not isinstance(passphrase, str) or not (12 <= len(passphrase) <= 256):
        raise ValueError("Enter a unique passphrase of 12-256 characters.")
    return bytearray(passphrase.encode("utf-8"))


def _derive_key(passphrase: str, salt: bytes) -> bytearray:
    pw = _pass_bytes(passphrase)
    try:
        return bytearray(hashlib.pbkdf2_hmac("sha256", pw, salt, ITERATIONS, dklen=32))
    finally:
        for i in range(len(pw)):
            pw[i] = 0


def _aad_bytes(salt_text: str, iv_text: str) -> bytes:
    return json.dumps(
        [FORMAT, KDF, ITERATIONS, CIPHER, salt_text, iv_text],
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def _validate_snapshot_bytes(snapshot: Any) -> bytearray:
    if (
        not isinstance(snapshot, dict)
        or snapshot.get("schema") != SNAPSHOT_SCHEMA
        or not isinstance(snapshot.get("records"), list)
        or len(snapshot["records"]) > MAX_RECORDS
    ):
        raise ValueError("Invalid workspace recovery snapshot.")
    raw = json.dumps(snapshot, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(raw) > MAX_PLAINTEXT_BYTES:
        raise ValueError("Recovery exceeds 96 KiB.")
    return bytearray(raw)


def encrypt_recovery(snapshot: dict[str, Any], passphrase: str) -> dict[str, Any]:
    """Encrypt an AYAT_WORKSPACE_RECOVERY_1 snapshot into an AYAT_ENCRYPTED_RECOVERY_1 envelope."""
    plaintext = _validate_snapshot_bytes(snapshot)
    key: bytearray | None = None
    try:
        salt = os.urandom(16)
        iv = os.urandom(12)
        salt_text = _b64url_encode(salt)
        iv_text = _b64url_encode(iv)
        key = _derive_key(passphrase, salt)
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        ciphertext = AESGCM(bytes(key)).encrypt(iv, bytes(plaintext), _aad_bytes(salt_text, iv_text))
        envelope = {
            "format": FORMAT,
            "kdf": KDF,
            "iterations": ITERATIONS,
            "cipher": CIPHER,
            "salt": salt_text,
            "iv": iv_text,
            "ciphertext": _b64url_encode(ciphertext),
        }
        if len(json.dumps(envelope, separators=(",", ":"))) > MAX_ENVELOPE_CHARS:
            raise ValueError("Encrypted envelope exceeds maximum size.")
        return envelope
    finally:
        for i in range(len(plaintext)):
            plaintext[i] = 0
        if key is not None:
            for i in range(len(key)):
                key[i] = 0


def decrypt_recovery(envelope: Any, passphrase: str) -> dict[str, Any]:
    """Authenticate and decrypt an AYAT_ENCRYPTED_RECOVERY_1 envelope."""
    if (
        not isinstance(envelope, dict)
        or len(envelope) != len(_FIELDS)
        or not all(k in envelope for k in _FIELDS)
        or envelope.get("format") != FORMAT
        or envelope.get("kdf") != KDF
        or type(envelope.get("iterations")) is not int
        or envelope.get("iterations") != ITERATIONS
        or envelope.get("cipher") != CIPHER
    ):
        raise ValueError("Invalid encrypted recovery format.")

    salt = _b64url_decode(envelope["salt"], 16, 16)
    iv = _b64url_decode(envelope["iv"], 12, 12)
    ciphertext = _b64url_decode(envelope["ciphertext"], 17, MAX_PLAINTEXT_BYTES + 16)
    key = _derive_key(passphrase, salt)
    plaintext: bytearray | None = None
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        dec = AESGCM(bytes(key)).decrypt(iv, ciphertext, _aad_bytes(envelope["salt"], envelope["iv"]))
        plaintext = bytearray(dec)
        snapshot = json.loads(dec.decode("utf-8"))
        _validate_snapshot_bytes(snapshot)
        return snapshot
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("Unable to unlock encrypted recovery. Check the passphrase and file.") from exc
    finally:
        for i in range(len(key)):
            key[i] = 0
        if plaintext is not None:
            for i in range(len(plaintext)):
                plaintext[i] = 0
