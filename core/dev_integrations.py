"""
core/dev_integrations.py — Separate authorized GitHub & Vercel tools.
Credentials come from the owner-managed local settings first, with legacy
environment-variable fallback. Tokens are not included in results or logs.
"""
from __future__ import annotations

import os
from typing import Any

import httpx

from core.multi_brain import _load_dotenv_once
from core.security_hub import audit_event, tool_execution_blocked
from memory.config_manager import load_api_keys


def github_user_repos(limit: int = 8) -> dict[str, Any]:
    if tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop active."}
    _load_dotenv_once()
    tok = (
        str(load_api_keys().get("github_token") or "").strip()
        or
        os.environ.get("GITHUB_TOKEN", "").strip()
        or os.environ.get("GITHUB_TOKEN_SECONDARY", "").strip()
        or os.environ.get("GITHUB_FINE_GRAINED_PAT", "").strip()
    )
    if not tok:
        return {"ok": False, "configured": False, "error": "GitHub token not configured."}
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.get(
                f"https://api.github.com/user/repos?sort=updated&per_page={max(1, min(20, limit))}",
                headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json"},
            )
        if r.status_code != 200:
            return {"ok": False, "status": r.status_code, "error": "Provider refused the request."}
        repos = [{"name": x.get("full_name"), "private": x.get("private"), "url": x.get("html_url")} for x in r.json()]
        audit_event("github_tool_list_repos", {"count": len(repos)})
        return {"ok": True, "repos": repos}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__}


def vercel_list_projects(limit: int = 10) -> dict[str, Any]:
    if tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop active."}
    tok = str(load_api_keys().get("vercel_token") or "").strip() or os.environ.get("VERCEL_TOKEN", "").strip()
    if not tok:
        return {"ok": False, "configured": False, "error": "Vercel token not configured."}
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.get(
                f"https://api.vercel.com/v9/projects?limit={max(1, min(20, limit))}",
                headers={"Authorization": f"Bearer {tok}"},
            )
        if r.status_code != 200:
            return {"ok": False, "status": r.status_code, "error": "Provider refused the request."}
        projs = [{"id": p.get("id"), "name": p.get("name"), "framework": p.get("framework")} for p in (r.json().get("projects") or [])]
        audit_event("vercel_tool_list_projects", {"count": len(projs)})
        return {"ok": True, "projects": projs}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__}
