"""
core/dev_integrations.py — Separate authorized GitHub & Vercel tools.
Credentials are loaded strictly from environment variables (GITHUB_TOKEN,
VERCEL_TOKEN) and never logged or committed.
"""
from __future__ import annotations

import os
from typing import Any

import httpx

from core.multi_brain import _load_dotenv_once
from core.security_hub import audit_event


def github_user_repos(limit: int = 8) -> dict[str, Any]:
    _load_dotenv_once()
    tok = (
        os.environ.get("GITHUB_TOKEN", "").strip()
        or os.environ.get("GITHUB_TOKEN_SECONDARY", "").strip()
        or os.environ.get("GITHUB_FINE_GRAINED_PAT", "").strip()
    )
    if not tok:
        return {"ok": False, "configured": False, "error": "GITHUB_TOKEN not set in environment."}
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.get(
                f"https://api.github.com/user/repos?sort=updated&per_page={max(1, min(20, limit))}",
                headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"},
            )
        if r.status_code != 200:
            return {"ok": False, "status": r.status_code, "error": r.text[:180]}
        repos = [{"name": x.get("full_name"), "private": x.get("private"), "url": x.get("html_url")} for x in r.json()]
        audit_event("github_tool_list_repos", {"count": len(repos)})
        return {"ok": True, "repos": repos}
    except Exception as e:
        return {"ok": False, "error": str(e)}


def vercel_list_projects(limit: int = 10) -> dict[str, Any]:
    tok = os.environ.get("VERCEL_TOKEN", "").strip()
    if not tok:
        return {"ok": False, "configured": False, "error": "VERCEL_TOKEN not set in environment."}
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.get(
                f"https://api.vercel.com/v9/projects?limit={max(1, min(20, limit))}",
                headers={"Authorization": f"Bearer {tok}"},
            )
        if r.status_code != 200:
            return {"ok": False, "status": r.status_code, "error": r.text[:180]}
        projs = [{"id": p.get("id"), "name": p.get("name"), "framework": p.get("framework")} for p in (r.json().get("projects") or [])]
        audit_event("vercel_tool_list_projects", {"count": len(projs)})
        return {"ok": True, "projects": projs}
    except Exception as e:
        return {"ok": False, "error": str(e)}
