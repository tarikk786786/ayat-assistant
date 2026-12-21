"""
core/ntfy_notifier.py — Lightweight ntfy push notification fallback for AYAT.

Used automatically when an outbound AYAT call (Asterisk/Linphone or browser)
cannot be answered or fails, ensuring Tarik still receives urgent reminders,
alerts, wake-up calls, and emergencies on Android & iOS.
"""
from __future__ import annotations

import logging
import urllib.error
import urllib.request
from typing import Any

from memory.config_manager import load_api_keys

log = logging.getLogger("ayat.ntfy")


def is_ntfy_configured() -> bool:
    """Return True when an ntfy topic is configured in api_keys.json."""
    cfg = load_api_keys()
    return bool(str(cfg.get("ntfy_topic") or "").strip())


def send_ntfy(
    title: str,
    message: str,
    priority: str = "high",
    tags: str | list[str] | None = None,
    topic: str | None = None,
    server_url: str | None = None,
    token: str | None = None,
    click_url: str | None = None,
    timeout_sec: float = 8.0,
) -> dict[str, Any]:
    """Send a push notification via ntfy.sh or a self-hosted ntfy server."""
    cfg = load_api_keys()
    t = (topic or str(cfg.get("ntfy_topic") or "")).strip()
    if not t:
        return {"ok": False, "error": "ntfy_topic not configured"}

    base = (server_url or str(cfg.get("ntfy_url") or "https://ntfy.sh")).strip().rstrip("/")
    tok = (token or str(cfg.get("ntfy_token") or "")).strip()
    url = f"{base}/{t.lstrip('/')}"

    tag_str = ",".join(tags) if isinstance(tags, list) else (tags or "telephone_receiver,sparkles")
    headers: dict[str, str] = {
        "Title": title[:120],
        "Priority": priority if priority in {"min", "low", "default", "high", "urgent", "max"} else "high",
        "Tags": tag_str,
        "Content-Type": "text/plain; charset=utf-8",
    }
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    if click_url:
        headers["Click"] = click_url

    req = urllib.request.Request(
        url,
        data=message.encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            return {"ok": 200 <= resp.status < 300, "status": resp.status, "url": url}
    except urllib.error.HTTPError as exc:
        log.warning("ntfy HTTP %s: %s", exc.code, exc.reason)
        return {"ok": False, "status": exc.code, "error": str(exc.reason)}
    except Exception as exc:
        log.warning("ntfy delivery failed: %s", exc)
        return {"ok": False, "error": str(exc)}
