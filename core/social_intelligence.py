"""
core/social_intelligence.py — Content calendar, drafting, and public Mastodon/RSS
trend monitoring with strict anti-spam and explicit-approval rules.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from core.security_hub import audit_event, wrap_untrusted

from core.paths import data_dir

BASE_DIR = data_dir()
CALENDAR_FILE = BASE_DIR / "memory" / "content_calendar.json"


def list_drafts() -> list[dict[str, Any]]:
    try:
        if CALENDAR_FILE.exists():
            data = json.loads(CALENDAR_FILE.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
    except Exception:
        pass
    return []


def add_draft(platform: str, topic: str, body: str, scheduled_for: str = "") -> dict[str, Any]:
    drafts = list_drafts()
    entry = {
        "id": int(time.time() * 1000) % 10_000_000,
        "platform": platform.strip() or "general",
        "topic": topic.strip(),
        "body": body.strip(),
        "scheduled_for": scheduled_for.strip(),
        "status": "draft_pending_approval",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    drafts.insert(0, entry)
    CALENDAR_FILE.parent.mkdir(parents=True, exist_ok=True)
    CALENDAR_FILE.write_text(json.dumps(drafts[:100], indent=2), encoding="utf-8")
    audit_event("social_draft_created", {"platform": entry["platform"], "topic": entry["topic"]})
    return {"ok": True, "draft": entry}


def fetch_mastodon_tag(tag: str, instance: str = "mastodon.social", limit: int = 5) -> dict[str, Any]:
    clean_tag = "".join(c for c in tag if c.isalnum() or c == "_")
    if not clean_tag:
        return {"ok": False, "error": "Invalid hashtag", "posts": []}
    url = f"https://{instance}/api/v1/timelines/tag/{urllib.parse.quote(clean_tag)}?limit={max(1, min(10, limit))}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AYAT-Social/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            items = json.loads(resp.read().decode("utf-8"))
        posts = [
            {
                "account": (it.get("account") or {}).get("acct", ""),
                "created_at": it.get("created_at", ""),
                "url": it.get("url", ""),
                "excerpt": (it.get("content") or "")[:200],
            }
            for it in items
        ]
        return {"ok": True, "posts": posts, "wrapped": wrap_untrusted("mastodon_public", json.dumps(posts))}
    except Exception as e:
        return {"ok": False, "error": str(e), "posts": []}
