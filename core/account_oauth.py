"""Owner-initiated native OAuth, using a short-lived loopback + PKCE session.

No embedded browser, background refresh, password collection, or bundled client
credentials. Only the existing access-token key is persisted on success.
"""
from __future__ import annotations

import base64
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import secrets
import threading
import time
import urllib.parse
import urllib.request
import webbrowser

from core.security_hub import tool_execution_blocked
from core.accounts_hub import set_account_token

GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
)
OAUTH = {
    "gmail": ("https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token", GOOGLE_SCOPES, "google_oauth_token"),
    "calendar": ("https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token", GOOGLE_SCOPES, "google_oauth_token"),
    "outlook": ("https://login.microsoftonline.com/common/oauth2/v2.0/authorize", "https://login.microsoftonline.com/common/oauth2/v2.0/token", ("https://graph.microsoft.com/Mail.Read",), "ms_graph_token"),
}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _exchange(url: str, data: dict) -> dict:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())
    with opener.open(req, timeout=10) as resp:
        raw = resp.read(65537)
        if len(raw) > 65536:
            raise ValueError("oversized token reply")
        value = json.loads(raw)
        if not isinstance(value, dict):
            raise ValueError("invalid token reply")
        return value


def sign_in(provider_id: str, client_id: str, client_secret: str = "", *,
            cancel: threading.Event | None = None, timeout: float = 120) -> dict:
    """Open system consent browser; block only the caller's worker thread."""
    cancel = cancel if cancel is not None else threading.Event()
    client_id, client_secret = client_id.strip(), client_secret.strip()
    google = provider_id in ("gmail", "calendar")

    def blocked():
        return cancel.is_set() or tool_execution_blocked()

    def result(status, ok=False):
        return {"ok": ok, "status": status, "id": provider_id, "send_verified": False}

    if provider_id not in OAUTH or not client_id or (google and not client_secret):
        return result("desktop_client_credentials_required")
    if blocked():
        return result("cancelled_or_emergency_stopped")
    auth_url, token_url, scopes, key = OAUTH[provider_id]
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    callback = {}

    class Handler(BaseHTTPRequestHandler):
        timeout = 2

        def log_message(self, *_):
            pass  # callback URL contains authorization code; never log it

        def do_GET(self):
            parsed = urllib.parse.urlsplit(self.path)
            query = urllib.parse.parse_qs(parsed.query)
            valid = parsed.path == "/oauth/callback" and secrets.compare_digest(query.get("state", [""])[0], state)
            if valid and not callback:
                callback["code"] = query.get("code", [""])[0]
                callback["denied"] = bool(query.get("error"))
            body = b"Return to AYAT to see the connection result." if valid else b"Invalid callback."
            self.send_response(200 if valid else 400)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    try:
        with HTTPServer(("127.0.0.1", 0), Handler) as server:
            server.timeout = .25
            host = "127.0.0.1" if google else "localhost"
            uri = f"http://{host}:{server.server_port}/oauth/callback"
            params = {"client_id": client_id, "redirect_uri": uri, "response_type": "code",
                      "scope": " ".join(scopes), "state": state, "code_challenge": challenge,
                      "code_challenge_method": "S256"}
            if not webbrowser.open(auth_url + "?" + urllib.parse.urlencode(params)):
                return result("browser_unavailable")
            deadline = time.monotonic() + min(180, max(1, timeout))
            while not callback and not blocked() and time.monotonic() < deadline:
                server.handle_request()
            if blocked():
                return result("cancelled_or_emergency_stopped")
            if not callback:
                return result("consent_timed_out")
            if callback.get("denied") or not callback.get("code"):
                return result("consent_denied")
        data = {"client_id": client_id, "code": callback["code"], "redirect_uri": uri,
                "code_verifier": verifier, "grant_type": "authorization_code"}
        if google:
            data["client_secret"] = client_secret
        else:
            data["scope"] = " ".join(scopes)
        reply = _exchange(token_url, data)
        token = reply.get("access_token")
        if not isinstance(token, str) or len(token) <= 8 or reply.get("error") or str(reply.get("token_type", "")).lower() != "bearer":
            return result("token_exchange_failed")
        if blocked():
            return result("cancelled_or_emergency_stopped")
        saved = set_account_token(key, token)
        return result("credential_saved_verify_required", bool(saved.get("ok")))
    except Exception:
        # No raw HTTP errors, authorization codes, or token responses in UI/logs.
        return result("sign_in_failed")
