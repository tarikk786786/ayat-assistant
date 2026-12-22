"""Verify an unconfigured Windows portable candidate; never overwrite installed AYAT."""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_NAMES = {"api_keys.json", "long_term.json", "owner_voiceprint.json",
                 "permissions.json", "audit_log.jsonl", "knowledge_index.db",
                 ".env", "credentials.json", "token.json"}


def inspect_candidate(exe: Path) -> dict:
    """Check exact bundled source integrity, launcher and complete installed size."""
    exe = exe.resolve()
    folder = exe.parent
    if not exe.is_file() or exe.name.casefold() != "ayat.exe":
        raise ValueError("Supply the actual AYAT.exe candidate")
    with exe.open("rb") as launcher:
        if launcher.read(2) != b"MZ":
            raise ValueError("Not a Windows PE launcher")
    payload = folder / "_internal"
    manifest = payload / "config" / "brain_hashes.json"
    if not manifest.is_file():
        raise ValueError("Missing bundled integrity manifest")
    hashes = json.loads(manifest.read_text(encoding="utf-8"))["hashes"]
    expected_paths = {"main.py", "core/gemini.py", "core/llm_client.py", "core/tasks/brain.py",
                      "core/tasks/engine.py", "providers/engine_pipeline.py"}
    if set(hashes) != expected_paths:
        raise ValueError("Protected source manifest does not cover the expected files")
    integrity = {}
    for rel, expected in hashes.items():
        source = payload / rel
        integrity[rel] = source.is_file() and (
            hashlib.sha256(source.read_bytes().replace(b"\r\n", b"\n")).hexdigest() == expected)
    files = [p for p in folder.rglob("*") if p.is_file()]
    private = [str(p.relative_to(folder)) for p in files if p.name.casefold() in PRIVATE_NAMES]
    return {"ok": all(integrity.values()) and not private, "launcher_bytes": exe.stat().st_size,
            "installed_bytes": sum(p.stat().st_size for p in files), "protected": integrity,
            "known_private_files": private, "candidate": str(exe),
            "scope": "known private filenames and protected bundled sources; not a complete secret scanner"}


def smoke_window(exe: Path, timeout: float = 40) -> dict:
    """First-run setup window only: no credentials, provider calls or audio tests."""
    if sys.platform != "win32":
        raise RuntimeError("EXE smoke check requires a Windows desktop")
    from ctypes import wintypes
    import psutil
    u = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    u.EnumWindows.argtypes = [callback_type, wintypes.LPARAM]
    u.IsWindowVisible.argtypes = [wintypes.HWND]
    u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    start = time.monotonic()
    process = subprocess.Popen([str(exe)], cwd=exe.parent)
    hwnd = None
    title = ""
    try:
        deadline = start + timeout
        while time.monotonic() < deadline and process.poll() is None:
            found = []
            @callback_type
            def enum(handle, _, _found=found):
                pid = wintypes.DWORD()
                u.GetWindowThreadProcessId(handle, ctypes.byref(pid))
                if pid.value == process.pid and u.IsWindowVisible(handle):
                    buf = ctypes.create_unicode_buffer(256)
                    u.GetWindowTextW(handle, buf, len(buf))
                    if "AYAT" in buf.value.upper():
                        _found.append((handle, buf.value))
                return True
            u.EnumWindows(enum, 0)
            if found:
                hwnd, title = found[0]
                break
            time.sleep(0.25)
        if not hwnd:
            return {"ok": False, "reason": "AYAT window not detected", "exit_code": process.poll()}
        startup = round(time.monotonic() - start, 2)
        time.sleep(3)
        alive = process.poll() is None
        rss = round(psutil.Process(process.pid).memory_info().rss / 2**20, 2) if alive else None
        return {"ok": alive, "window_title": title, "startup_seconds": startup,
                "rss_mib": rss, "scope": "first-run setup window stayed open for 3 seconds"}
    finally:
        if process.poll() is None:
            if hwnd:
                u.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE for our candidate only
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=5)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    choices = parser.add_mutually_exclusive_group(required=True)
    choices.add_argument("--build", action="store_true", help="Build with the current Python environment")
    choices.add_argument("--candidate", type=Path, help="Existing clean candidate AYAT.exe")
    parser.add_argument("--smoke", action="store_true", help="Launch just the clean candidate setup window")
    parser.add_argument("--out", type=Path, default=ROOT / "qa-candidate.json")
    args = parser.parse_args()
    if sys.platform != "win32":
        parser.error("Use this tool on Windows")
    if args.build:
        # Require a clean checkout so the build never packages live runtime state.
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"],
                                cwd=ROOT, text=True, capture_output=True, check=True)
        if status.stdout.strip():
            parser.error("Build from a clean separate Git checkout; existing data is not copied")
        for private in PRIVATE_NAMES:
            if any(ROOT.joinpath(directory, private).is_file()
                   for directory in ("config", "memory", "core", "plugins", "actions")):
                parser.error("Private runtime data present. Use a fresh checkout.")
        build = subprocess.run([sys.executable, str(ROOT / "build_windows_exe.py")],
                               cwd=ROOT, text=True, capture_output=True,
                               encoding="utf-8", errors="replace")
        print(build.stdout)
        print(build.stderr, file=sys.stderr)
        if build.returncode:
            return build.returncode
        line = next((line for line in reversed(build.stdout.splitlines())
                     if line.startswith("BUILD_RESULT_JSON=")), None)
        if not line:
            raise RuntimeError("Build did not return a candidate path")
        exe = Path(json.loads(line.split("=", 1)[1])["path"])
    else:
        exe = args.candidate.resolve()
    result = inspect_candidate(exe)
    if result["ok"] and args.smoke:
        result["smoke"] = smoke_window(exe)
        result["ok"] = result["ok"] and result["smoke"]["ok"]
    else:
        result["smoke"] = {"status": "not run"}
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
