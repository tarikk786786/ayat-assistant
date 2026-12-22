"""
build_windows_exe.py — Reproducible, secret-free Windows production build for AYAT.

Builds dist/AYAT/AYAT.exe using PyInstaller (--onedir, --noconsole, icon=config/ayat.ico),
excluding dev/test tools and never bundling user secrets or personal memories.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import site
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
def _pyinstaller_command() -> list[str]:
    override = os.environ.get("AYAT_PYINSTALLER")
    if override:
        exe = Path(override)
        return [str(exe)] if exe.is_file() else []
    # Use the invoking environment, not an Antigravity-specific absolute path.
    if importlib.util.find_spec("PyInstaller") is not None:
        return [sys.executable, "-m", "PyInstaller"]
    legacy = ROOT / "evaluation" / ".venv" / "Scripts" / "pyinstaller.exe"
    return [str(legacy)] if legacy.is_file() else []

def _detect_base_sites() -> list[Path]:
    sites: list[Path] = []
    env_site = os.environ.get("AYAT_BUILD_SITE")
    if env_site:
        for part in env_site.split(os.pathsep):
            p = Path(part.strip())
            if part.strip() and p.exists() and p not in sites:
                sites.append(p)
    for cand in (sysconfig.get_path("purelib"), site.getusersitepackages()):
        if cand:
            p = Path(cand)
            if p.exists() and p not in sites:
                sites.append(p)
    return sites
BASE_SITES = _detect_base_sites()

DATA_DIRS = [
    ("gui", "gui"),
    ("core", "core"),
    ("dashboard", "dashboard"),
    ("providers", "providers"),
    ("actions", "actions"),
    ("plugins", "plugins"),
    ("locales", "locales"),
    ("agents", "agents"),
    ("models", "models"),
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
    "providers.tts_kokoro",
]


def main() -> int:
    installer = _pyinstaller_command()
    if not installer:
        print("PyInstaller not found in this environment. Install it in the build venv.")
        return 1

    dist_dir = ROOT / "dist"
    build_dir = ROOT / "build"
    # Build in a fresh directory. Never remove or overwrite an installed copy,
    # including legacy runtime data that may live inside _internal.
    dist_dir.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="ayat-candidate-", dir=dist_dir))
    cmd = [
        *installer,
        "--noconfirm",
        "--clean",
        "--onedir",
        "--windowed",
        "--name", "AYAT",
        "--distpath", str(stage),
        "--workpath", str(build_dir / stage.name),
        "--icon", str(ROOT / "config" / "ayat.ico"),
        "--paths", str(ROOT),
    ]
    for s in BASE_SITES:
        cmd.extend(["--paths", str(s)])

    for src, dst in DATA_DIRS:
        p = ROOT / src
        if p.exists():
            cmd.extend(["--add-data", f"{p};{dst}"])

    # Include only public icon and integrity metadata (never user config or secrets).
    for icon_name in ("ayat.ico", "ayat_icon.png", "brain_hashes.json"):
        ip = ROOT / "config" / icon_name
        if ip.exists():
            cmd.extend(["--add-data", f"{ip};config"])

    for mod in EXCLUDES:
        cmd.extend(["--exclude-module", mod])
    for mod in HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", mod])
    # Retain installed optional lightweight voices/connectors; do not install
    # models or packages implicitly during a build.
    for mod in ("miniaudio", "edge_tts", "mcp", "websockets", "truststore"):
        if importlib.util.find_spec(mod) is not None:
            cmd.extend(["--hidden-import", mod])

    cmd.extend(["--add-data", f"{ROOT / 'main.py'};."])
    cmd.append(str(ROOT / "main.py"))

    print("Building AYAT.exe...")
    env = os.environ.copy()
    if BASE_SITES:
        env["PYTHONPATH"] = os.pathsep.join([str(ROOT), *(str(s) for s in BASE_SITES)])
    res = subprocess.run(cmd, cwd=str(ROOT), env=env, check=False)
    if res.returncode != 0:
        return res.returncode

    # Ensure empty runtime folders exist beside AYAT.exe without any user secrets
    out_app = stage / "AYAT"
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

    if not (out_app / "AYAT.exe").is_file():
        print("BUILD_FAILED: PyInstaller did not produce AYAT.exe")
        return 1
    installed = dist_dir / "AYAT"
    if not installed.exists():
        out_app.rename(installed)
        stage.rmdir()
        out_app = installed
    else:
        print(f"Existing installation preserved. Test candidate before migrating user data: {out_app}")
    exe_path = out_app / "AYAT.exe"
    total_bytes = sum(p.stat().st_size for p in out_app.rglob("*") if p.is_file())
    print(f"BUILD_OK: {exe_path} (launcher {exe_path.stat().st_size / 1048576:.2f} MB, total installed tree {total_bytes / 1048576:.2f} MB)")
    print("BUILD_RESULT_JSON=" + json.dumps({"path": str(exe_path), "launcher_bytes": exe_path.stat().st_size,
                                            "installed_bytes": total_bytes}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
