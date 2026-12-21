"""
build_windows_exe.py — Reproducible, secret-free Windows production build for AYAT.

Builds dist/AYAT/AYAT.exe using PyInstaller (--onedir, --noconsole, icon=config/ayat.ico),
excluding dev/test tools and never bundling user secrets or personal memories.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PYINSTALLER = Path(os.environ.get("AYAT_PYINSTALLER") or (ROOT / "evaluation" / ".venv" / "Scripts" / "pyinstaller.exe"))
def _detect_base_site() -> Path | None:
    env_site = os.environ.get("AYAT_BUILD_SITE")
    if env_site and Path(env_site).exists():
        return Path(env_site)
    import sysconfig
    purelib = sysconfig.get_path("purelib")
    if purelib and Path(purelib).exists():
        return Path(purelib)
    return None
BASE_SITE = _detect_base_site()

DATA_DIRS = [
    ("gui", "gui"),
    ("core", "core"),
    ("dashboard", "dashboard"),
    ("providers", "providers"),
    ("actions", "actions"),
    ("plugins", "plugins"),
    ("locales", "locales"),
    ("agents", "agents"),
]

EXCLUDES = [
    "pytest",
    "deepeval",
    "ruff",
    "coverage",
    "matplotlib",
    "plotly",
    "tkinter.test",
]

HIDDEN_IMPORTS = [
    "uvicorn.logging",
    "uvicorn.loops.auto",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan.on",
    "fastapi",
    "starlette",
    "cryptography",
    "sounddevice",
    "psutil",
    "google.genai",
    "core.asterisk_bridge",
    "core.ntfy_notifier",
    "core.call_manager",
    "core.multi_brain",
    "core.continuous_discovery",
]


def main() -> int:
    if not PYINSTALLER.exists():
        print(f"PyInstaller not found at {PYINSTALLER}")
        return 1

    dist_dir = ROOT / "dist"
    build_dir = ROOT / "build"
    # Preserve existing runtime user data (config/, memory/, logs/, exports/, backups/)
    # when rebuilding dist/AYAT; only clean PyInstaller internals and build cache.
    for d in (dist_dir / "AYAT" / "_internal", build_dir / "AYAT"):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
    old_exe = dist_dir / "AYAT" / "AYAT.exe"
    if old_exe.exists():
        old_exe.unlink()

    cmd = [
        str(PYINSTALLER),
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name", "AYAT",
        "--icon", str(ROOT / "config" / "ayat.ico"),
        "--paths", str(ROOT),
    ]
    if BASE_SITE.exists():
        cmd.extend(["--paths", str(BASE_SITE)])

    for src, dst in DATA_DIRS:
        p = ROOT / src
        if p.exists():
            cmd.extend(["--add-data", f"{p};{dst}"])

    # Include icon assets only (never config/api_keys.json, certs, or asterisk secrets)
    for icon_name in ("ayat.ico", "ayat_icon.png"):
        ip = ROOT / "config" / icon_name
        if ip.exists():
            cmd.extend(["--add-data", f"{ip};config"])

    for mod in EXCLUDES:
        cmd.extend(["--exclude-module", mod])
    for mod in HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", mod])

    cmd.append(str(ROOT / "main.py"))

    print("Building AYAT.exe...")
    import os
    env = os.environ.copy()
    if BASE_SITE.exists():
        env["PYTHONPATH"] = f"{ROOT}{os.pathsep}{BASE_SITE}"
    res = subprocess.run(cmd, cwd=str(ROOT), env=env)
    if res.returncode != 0:
        return res.returncode

    # Ensure empty runtime folders exist beside AYAT.exe without any user secrets
    out_app = dist_dir / "AYAT"
    for sub in ("config", "memory", "logs", "exports", "backups"):
        (out_app / sub).mkdir(exist_ok=True)
    # Copy static dashboard & face_model.obj cleanly beside EXE for get_base_dir()
    for rel in ("dashboard/static", "core/face_model.obj", "core/prompt.txt"):
        src_p = ROOT / rel
        dst_p = out_app / rel
        if src_p.is_dir():
            if not dst_p.exists():
                shutil.copytree(src_p, dst_p)
        elif src_p.is_file():
            dst_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_p, dst_p)

    exe_path = out_app / "AYAT.exe"
    print(f"BUILD_OK: {exe_path} ({exe_path.stat().st_size / 1048576:.2f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
