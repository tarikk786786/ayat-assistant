"""
core/upgrader.py — Automatic model & upstream source upgrader for AYAT (Made by TARIK).

Keeps AYAT up to date with:
  1. Best & latest available Gemini Live and REST models from the user's API key.
  2. Upstream source improvements from https://github.com/FatihMakes/Mark-LVIII
     while strictly preserving AYAT's persona, Indian girl voice, Muslim/Indian
     emotional identity, and TARIK branding.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from typing import Callable, Optional

UPSTREAM_REPO = "https://github.com/FatihMakes/Mark-LVIII"
UPSTREAM_GIT = "https://github.com/FatihMakes/Mark-LVIII.git"
UPSTREAM_API = "https://api.github.com/repos/FatihMakes/Mark-LVIII/commits/main"

from core.paths import data_dir

BASE_DIR = data_dir()
CONFIG_DIR = BASE_DIR / "config"
STATE_FILE = CONFIG_DIR / "upgrade_state.json"
MODEL_CACHE_FILE = CONFIG_DIR / "model_upgrades.json"

# Files that define AYAT's identity, voice, and TARIK branding — preserved across
# any upstream source merge.
PRESERVED_AYAT_FILES = (
    "core/prompt.txt",
    "core/upgrader.py",
    "core/tts.py",
    "memory/config_manager.py",
    "gui/theme.py",
    "gui/hud.py",
    "gui/overlays.py",
    "gui/window.py",
    "dashboard/static/app.html",
    "dashboard/static/login.html",
)

_CHECK_INTERVAL_SEC = 12 * 3600  # 12 hours between automatic GitHub checks
_VERSION_RE = re.compile(r"gemini-(\d+)(?:\.(\d+))?(?:\.(\d+))?", re.IGNORECASE)


def _load_json(path: Path) -> dict:
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
    except Exception:
        pass
    return {}


def _save_json(path: Path, data: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(path)


def _parse_version(model_name: str) -> tuple[int, int, int]:
    m = _VERSION_RE.search(model_name or "")
    if not m:
        return (0, 0, 0)
    return (
        int(m.group(1) or 0),
        int(m.group(2) or 0),
        int(m.group(3) or 0),
    )


def load_cached_models() -> dict:
    """Return cached upgraded model lists from config/model_upgrades.json."""
    return _load_json(MODEL_CACHE_FILE)


def discover_and_upgrade_models(api_key: Optional[str] = None) -> dict:
    """Query Gemini API for available models and upgrade ladders if newer ones exist.

    Returns a summary dict:
      {
        "ok": bool,
        "upgraded": bool,
        "live_model": str,
        "fast_top": list[str],
        "smart_top": list[str],
        "message": str,
      }
    """
    try:
        if not api_key:
            from memory.config_manager import get_gemini_key
            api_key = get_gemini_key()
        if not api_key:
            return {"ok": False, "upgraded": False, "message": "No Gemini API key configured."}

        from google import genai
        client = genai.Client(api_key=api_key)
        models = list(client.models.list())
    except Exception as e:
        return {"ok": False, "upgraded": False, "message": f"Model discovery failed: {e}"}

    live_candidates: list[tuple[tuple[int, int, int, int], str]] = []
    fast_candidates: list[tuple[tuple[int, int, int, int], str]] = []
    smart_candidates: list[tuple[tuple[int, int, int, int], str]] = []

    for m in models:
        full_name = str(getattr(m, "name", "") or "")
        short_name = full_name.removeprefix("models/")
        low = short_name.lower()
        actions = [str(a).lower() for a in (getattr(m, "supported_actions", None) or [])]

        # Skip non-chat/non-live specialized models
        if any(bad in low for bad in ("embedding", "imagen", "veo", "aqa", "robotics", "transcribe", "translate", "tts")):
            continue

        ver = _parse_version(low)
        # Support non-numeric / unversioned valid aliases (e.g. *-latest, *-exp)
        # with lowest numeric priority (0, 0, 0) instead of skipping them.

        # Live audio models
        if "bidigeneratecontent" in actions or "live" in low or "native-audio" in low:
            # Prefer flash-live / native-audio over experimental unknown variants
            tier_bonus = 2 if "flash-live" in low else (1 if "native-audio" in low else 0)
            live_candidates.append(((*ver, tier_bonus), full_name if full_name.startswith("models/") else f"models/{short_name}"))
            continue

        # REST generateContent models
        if not actions or "generatecontent" in actions:
            if "flash-lite" in low:
                tier_bonus = 1 if "preview" not in low else 0
                fast_candidates.append(((*ver, tier_bonus), short_name))
            elif "flash" in low:
                tier_bonus = 2 if "preview" not in low else 1
                smart_candidates.append(((*ver, tier_bonus), short_name))
            elif "pro" in low:
                tier_bonus = 1 if "preview" not in low else 0
                smart_candidates.append(((*ver, tier_bonus), short_name))

    live_candidates.sort(key=lambda x: x[0], reverse=True)
    fast_candidates.sort(key=lambda x: x[0], reverse=True)
    smart_candidates.sort(key=lambda x: x[0], reverse=True)

    live_list = [name for _, name in live_candidates][:4]
    fast_list = [name for _, name in fast_candidates][:6]
    smart_list = [name for _, name in smart_candidates][:6]

    prev = load_cached_models()
    upgraded = False
    payload = {
        "updated_at": int(time.time()),
        "live_models": live_list or prev.get("live_models", []),
        "fast_models": fast_list or prev.get("fast_models", []),
        "smart_models": smart_list or prev.get("smart_models", []),
    }

    if (
        payload["live_models"] != prev.get("live_models")
        or payload["fast_models"] != prev.get("fast_models")
        or payload["smart_models"] != prev.get("smart_models")
    ):
        upgraded = True
        _save_json(MODEL_CACHE_FILE, payload)

    # Apply immediately to core.gemini in-memory ladders if loaded
    try:
        from core import gemini as _cg
        _cg.apply_upgraded_models(payload)
    except Exception:
        pass

    best_live = (payload["live_models"] or ["models/gemini-3.1-flash-live-preview"])[0]
    return {
        "ok": True,
        "upgraded": upgraded,
        "live_model": best_live,
        "fast_top": payload["fast_models"][:3],
        "smart_top": payload["smart_models"][:3],
        "message": (
            f"Models checked. Best Live model: {best_live}"
            + (" (upgraded)" if upgraded else " (already latest)")
        ),
    }


def _git(*args: str, timeout: float = 20.0) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def check_upstream_updates(force: bool = False) -> dict:
    """Check https://github.com/FatihMakes/Mark-LVIII for new commits."""
    state = _load_json(STATE_FILE)
    now = int(time.time())
    if not force and (now - int(state.get("last_checked", 0))) < _CHECK_INTERVAL_SEC:
        return {
            "ok": True,
            "skipped": True,
            "update_available": bool(state.get("pending_update", False)),
            "latest_sha": state.get("last_upstream_sha", ""),
            "message": "Checked recently.",
        }

    try:
        req = urllib.request.Request(
            UPSTREAM_API,
            headers={"User-Agent": "AYAT-Assistant-Upgrader/1.0", "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        latest_sha = str(data.get("sha") or "")[:12]
        commit_msg = str((data.get("commit") or {}).get("message") or "").splitlines()[0]
        commit_date = str(((data.get("commit") or {}).get("committer") or {}).get("date") or "")
    except Exception as e:
        return {"ok": False, "update_available": False, "message": f"Could not reach upstream GitHub: {e}"}

    applied_sha = str(state.get("last_applied_sha") or "")
    if not applied_sha and (BASE_DIR / ".git").exists():
        res = _git("rev-parse", "--short=12", "HEAD")
        if res.returncode == 0:
            applied_sha = res.stdout.strip()

    update_available = bool(latest_sha and latest_sha != applied_sha)
    state.update({
        "last_checked": now,
        "last_upstream_sha": latest_sha,
        "last_upstream_message": commit_msg,
        "last_upstream_date": commit_date,
        "last_applied_sha": applied_sha,
        "pending_update": update_available,
    })
    _save_json(STATE_FILE, state)

    return {
        "ok": True,
        "update_available": update_available,
        "current_sha": applied_sha,
        "latest_sha": latest_sha,
        "latest_message": commit_msg,
        "latest_date": commit_date,
        "url": UPSTREAM_REPO,
        "message": (
            f"Upstream update available ({latest_sha}: {commit_msg})"
            if update_available
            else f"Source is up to date with {UPSTREAM_REPO} ({latest_sha})."
        ),
    }


def apply_upstream_upgrade() -> dict:
    """Pull upstream updates from Mark-LVIII while preserving AYAT's persona, voice & TARIK branding."""
    if not (BASE_DIR / ".git").exists():
        return {"ok": False, "message": "Not a git repository; cannot auto-merge upstream source."}

    # Ensure upstream remote exists
    remotes = _git("remote").stdout.splitlines()
    if "upstream" not in remotes:
        _git("remote", "add", "upstream", UPSTREAM_GIT)
    else:
        _git("remote", "set-url", "upstream", UPSTREAM_GIT)

    fetch = _git("fetch", "upstream", "main", timeout=45.0)
    if fetch.returncode != 0:
        return {"ok": False, "message": f"git fetch failed: {fetch.stderr.strip()}"}

    up_sha = _git("rev-parse", "--short=12", "upstream/main").stdout.strip()
    head_sha = _git("rev-parse", "--short=12", "HEAD").stdout.strip()

    # Verified pre-upgrade backup is mandatory before touching source
    from core.backup_manager import create_backup, restore_backup
    bk = create_backup(label="pre-upstream-upgrade")
    if not bk.get("ok"):
        return {"ok": False, "message": f"Pre-upgrade backup failed ({bk.get('error')}); upgrade aborted safely."}

    # Backup preserved AYAT files in a temp folder before merge
    backup_dir = CONFIG_DIR / ".ayat_upgrade_backup"
    if backup_dir.exists():
        shutil.rmtree(backup_dir, ignore_errors=True)
    for rel in PRESERVED_AYAT_FILES:
        src = BASE_DIR / rel
        if src.exists():
            dst = backup_dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    # Stash any uncommitted local work instead of force-committing
    dirty = bool(_git("status", "--porcelain").stdout.strip())
    stashed = False
    if dirty:
        st = _git("stash", "push", "-u", "-m", "ayat-pre-upgrade")
        stashed = (st.returncode == 0)

    merge = _git("merge", "upstream/main", "--no-edit", "-X", "ours", timeout=45.0)
    if merge.returncode != 0:
        _git("merge", "--abort")
        if stashed:
            _git("stash", "pop")
        shutil.rmtree(backup_dir, ignore_errors=True)
        return {"ok": False, "message": f"Merge aborted safely: {merge.stderr.strip()}"}

    # Restore preserved AYAT identity, voice, and TARIK branding files
    for rel in PRESERVED_AYAT_FILES:
        src = backup_dir / rel
        if src.exists():
            dst = BASE_DIR / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    shutil.rmtree(backup_dir, ignore_errors=True)

    # Test upgraded files including main.py before finalizing; auto-rollback if compile check fails
    import sys as _sys
    chk_main = subprocess.run([_sys.executable, "-m", "py_compile", "main.py"], cwd=str(BASE_DIR), capture_output=True)
    chk = subprocess.run([_sys.executable, "-m", "compileall", "-q", "core", "gui", "plugins", "actions", "memory", "dashboard"], cwd=str(BASE_DIR), capture_output=True)
    if chk_main.returncode != 0 or chk.returncode != 0:
        _git("merge", "--abort")
        _git("reset", "--hard", head_sha)
        rb = restore_backup(bk["path"])
        if stashed:
            _git("stash", "pop")
        return {
            "ok": False,
            "rolled_back": True,
            "restore_verified": bool(rb.get("ok") and rb.get("verified")),
            "message": "Upgrade failed compile check (including main.py) and was rolled back with backup verification.",
        }
    if stashed:
        _git("stash", "pop")

    state = _load_json(STATE_FILE)
    state["last_applied_sha"] = up_sha
    state["last_upstream_sha"] = up_sha
    state["pending_update"] = False
    _save_json(STATE_FILE, state)

    return {
        "ok": True,
        "previous_sha": head_sha,
        "updated_sha": up_sha,
        "message": (
            f"Upgraded source from {UPSTREAM_REPO} ({up_sha}) while preserving "
            "AYAT's persona, Indian girl voice, and TARIK branding. Restart AYAT to load all changes."
        ),
    }


def run_full_upgrade(apply_source: bool = False) -> dict:
    """Check and upgrade both Gemini models and (optionally) upstream source."""
    model_res = discover_and_upgrade_models()
    upstream_res = check_upstream_updates(force=True)
    source_res = None
    if apply_source and upstream_res.get("ok") and upstream_res.get("update_available"):
        source_res = apply_upstream_upgrade()
    return {
        "models": model_res,
        "upstream": upstream_res,
        "source_applied": source_res,
    }


def start_background_upgrade_check(log_fn: Optional[Callable[[str], None]] = None) -> None:
    """Run a non-blocking startup check for latest models and upstream source."""
    def _worker():
        time.sleep(5.0)
        try:
            m_res = discover_and_upgrade_models()
            if m_res.get("ok") and m_res.get("upgraded") and log_fn:
                log_fn(f"SYS: {m_res['message']}")
        except Exception:
            pass
        try:
            u_res = check_upstream_updates(force=False)
            if u_res.get("ok") and u_res.get("update_available") and log_fn:
                log_fn(
                    f"SYS: Upstream update available on Mark-LVIII ({u_res.get('latest_sha')}). "
                    "Say 'Ayat, upgrade yourself' to sync."
                )
        except Exception:
            pass

    t = threading.Thread(target=_worker, name="ayat-upgrader", daemon=True)
    t.start()


if __name__ == "__main__":
    import sys
    apply_src = "--no-source" not in sys.argv
    res = run_full_upgrade(apply_source=apply_src)
    print(json.dumps(res, indent=2))
