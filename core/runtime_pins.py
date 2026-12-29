"""SHA-256 pin verification for optional Rev30 Windows runtime & router payloads.

Matches the exact validation rules of AYAT-Rev30-Windows-x64 `installer/portable.mjs`
without bundling binaries into git or performing network downloads.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from pathlib import Path
from typing import Any

_MAX_RUNTIME_FILE_BYTES = 512 * 1024 * 1024
_RUNTIME_PATH_RE = re.compile(r"^(node|whisper|models|licenses)/[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
_VAD_MODEL = "models/ggml-silero-v6.2.0.bin"
_STT_MODEL = "models/ggml-base.bin"


def default_rev30_runtime_dir() -> Path:
    """User-local gitignored directory where verified Rev30 binaries are staged."""
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "AYAT" / "runtime" / "rev30"
    return Path.home() / ".local" / "share" / "AYAT" / "runtime" / "rev30"


def _default_pins_dir() -> Path:
    return Path(__file__).resolve().parent.parent / "docs" / "rev30_reference"


def _is_plain_file(path: Path) -> os.stat_result:
    st = os.lstat(path)
    if path.is_symlink() or not os.path.isfile(path):
        raise ValueError(f"Unsafe or missing file: {path}")
    return st


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_pin_manifest(path: Path | None = None, *, kind: str = "runtime") -> dict[str, Any]:
    target = path or (_default_pins_dir() / ("router-pins.json" if kind == "router" else "runtime-pins.json"))
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid pin manifest object")
    return data


def validate_runtime_pins(manifest: dict[str, Any], *, require_node: bool = False) -> list[dict[str, Any]]:
    if (
        manifest.get("schema") != 1
        or manifest.get("target") != "win32-x64"
        or manifest.get("speechOnly") is not True
        or not isinstance(manifest.get("files"), list)
        or not (1 <= len(manifest["files"]) <= 100)
    ):
        raise ValueError("Invalid Windows runtime pin manifest")

    seen: set[str] = set()
    files: list[dict[str, Any]] = []
    for entry in manifest["files"]:
        if not isinstance(entry, dict):
            raise ValueError("Invalid runtime pin entry")
        rel = entry.get("path")
        size = entry.get("bytes")
        digest = entry.get("sha256")
        if (
            not isinstance(rel, str)
            or not _RUNTIME_PATH_RE.match(rel)
            or rel.endswith(".")
            or rel.endswith(" ")
            or type(size) is not int
            or not (0 < size < _MAX_RUNTIME_FILE_BYTES)
            or not isinstance(digest, str)
            or not _SHA256_RE.match(digest)
        ):
            raise ValueError(f"Invalid pinned runtime member: {rel!r}")
        low = rel.lower()
        if low in seen:
            raise ValueError(f"Duplicate runtime path: {rel}")
        seen.add(low)
        files.append(entry)

    if require_node and "node/node.exe" not in seen:
        raise ValueError("Missing mandatory node/node.exe")
    if "whisper/whisper-cli.exe" not in seen or _STT_MODEL not in seen:
        raise ValueError("Missing mandatory whisper-cli.exe or ggml-base.bin")
    models = {p for p in seen if p.startswith("models/")}
    if not models.issubset({_STT_MODEL, _VAD_MODEL}):
        raise ValueError(f"Unexpected model weights: {sorted(models)}")
    has_vad = _VAD_MODEL in seen
    if has_vad != (manifest.get("vadModel") == _VAD_MODEL):
        raise ValueError("Undeclared or missing VAD model entry")
    return files


def verify_speech_runtime(
    runtime_dir: Path | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify whisper/, models/, and optional licenses/ files against SHA-256 pins."""
    base = Path(runtime_dir) if runtime_dir is not None else default_rev30_runtime_dir()
    if not base.exists() or base.is_symlink() or not base.is_dir():
        return {"ok": False, "error": f"Runtime directory unavailable: {base}"}

    try:
        m = manifest if manifest is not None else load_pin_manifest(kind="runtime")
        entries = validate_runtime_pins(m, require_node=False)
        # Skip node/ entries when staging speech-only runtime inside Python AYAT.
        speech_entries = [
            e for e in entries
            if e["path"].startswith(("whisper/", "models/"))
            or e["path"].lower() in ("licenses/whisper-license.txt", "licenses/silero-license.txt")
        ]
        verified = 0
        total_bytes = 0
        for entry in speech_entries:
            rel = entry["path"]
            p = base.joinpath(*rel.split("/"))
            st = _is_plain_file(p)
            if st.st_size != entry["bytes"]:
                return {"ok": False, "error": f"Size mismatch: {rel}"}
            actual = file_sha256(p)
            if actual != entry["sha256"]:
                return {"ok": False, "error": f"SHA-256 mismatch: {rel}"}
            verified += 1
            total_bytes += st.st_size
        return {
            "ok": True,
            "runtime_dir": str(base),
            "files": verified,
            "bytes": total_bytes,
            "whisper_cli": str(base / "whisper" / "whisper-cli.exe"),
            "stt_model": str(base / "models" / "ggml-base.bin"),
            "vad_model": str(base / "models" / "ggml-silero-v6.2.0.bin") if (base / "models" / "ggml-silero-v6.2.0.bin").is_file() else None,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def verify_router_binary(
    router_dir: Path | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify the optional, separately started OmniRoute Windows binary against pins."""
    base = Path(router_dir) if router_dir is not None else (default_rev30_runtime_dir() / "router")
    if not base.exists() or base.is_symlink() or not base.is_dir():
        return {"ok": False, "error": f"Router directory unavailable: {base}"}

    try:
        m = manifest if manifest is not None else load_pin_manifest(kind="router")
        if (
            m.get("schema") != 1
            or m.get("target") != "win32-x64"
            or m.get("version") != "3.8.56"
            or not isinstance(m.get("files"), list)
            or len(m["files"]) != 2
        ):
            raise ValueError("Invalid router pin manifest")
        for entry in m["files"]:
            rel = entry.get("path", "")
            p = base / rel
            st = _is_plain_file(p)
            if st.st_size != entry.get("bytes"):
                return {"ok": False, "error": f"Router size mismatch: {rel}"}
            if file_sha256(p) != entry.get("sha256"):
                return {"ok": False, "error": f"Router SHA-256 mismatch: {rel}"}
        return {
            "ok": True,
            "version": m["version"],
            "executable": str(base / "OmniRoute.3.8.56.exe"),
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
