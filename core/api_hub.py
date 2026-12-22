"""
core/api_hub.py — Universal, self-updating worldwide API discovery, OpenAPI
specification parser, SQLite FTS5 registry, intelligent selection, rate-limited
cached invocation with automatic fallback, and 24-hour background sync.
Never executes untrusted repository code.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import re
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

from core.security_hub import audit_event, wrap_untrusted

from core.paths import data_dir

BASE_DIR = data_dir()
DB_PATH = BASE_DIR / "memory" / "api_registry.db"
STATE_FILE = BASE_DIR / "config" / "api_hub_state.json"

SYNC_INTERVAL_SEC = 24 * 3600
_CACHE_TTL_SEC = 300
_CACHE_MAX = 128
_RATE_LIMIT_PER_MIN = 30

_lock = threading.RLock()
_resp_cache: dict[str, tuple[float, dict[str, Any]]] = {}
_rate_buckets: dict[str, list[float]] = {}

# Curated free, reputable, keyless starter APIs across global categories
SEED_APIS: tuple[dict[str, Any], ...] = (
    {"name": "Open-Meteo Weather", "base_url": "https://api.open-meteo.com", "category": "weather", "country": "Global", "language": "en", "auth_type": "none", "pricing": "free", "approved": 1, "notes": "Forecasts & current weather"},
    {"name": "OpenLibrary Search", "base_url": "https://openlibrary.org", "category": "books", "country": "Global", "language": "en", "auth_type": "none", "pricing": "free", "approved": 1, "notes": "Book metadata & ISBN search"},
    {"name": "Gutendex Public Domain", "base_url": "https://gutendex.com", "category": "books", "country": "Global", "language": "en", "auth_type": "none", "pricing": "free", "approved": 1, "notes": "Project Gutenberg catalog"},
    {"name": "Nominatim OpenStreetMap", "base_url": "https://nominatim.openstreetmap.org", "category": "geolocation", "country": "Global", "language": "multi", "auth_type": "none", "pricing": "free", "approved": 1, "notes": "Global geocoding & places"},
    {"name": "GitHub REST API", "base_url": "https://api.github.com", "category": "developer", "country": "Global", "language": "en", "auth_type": "none", "pricing": "free", "approved": 1, "notes": "Repositories, code & releases"},
    {"name": "REST Countries", "base_url": "https://restcountries.com", "category": "geography", "country": "Global", "language": "multi", "auth_type": "none", "pricing": "free", "approved": 1, "notes": "Countries, currencies & languages"},
    {"name": "Frankfurter FX", "base_url": "https://api.frankfurter.app", "category": "finance", "country": "Global", "language": "en", "auth_type": "none", "pricing": "free", "approved": 1, "notes": "ECB currency exchange rates"},
    {"name": "Wikipedia REST", "base_url": "https://en.wikipedia.org/api/rest_v1", "category": "knowledge", "country": "Global", "language": "multi", "auth_type": "none", "pricing": "free", "approved": 1, "notes": "Encyclopedia summaries"},
)


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(DB_PATH))
    try:
        c.execute(
        """CREATE TABLE IF NOT EXISTS apis (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            source_repo TEXT DEFAULT '',
            base_url TEXT UNIQUE NOT NULL,
            openapi_url TEXT DEFAULT '',
            category TEXT DEFAULT 'general',
            country TEXT DEFAULT 'Global',
            language TEXT DEFAULT 'en',
            auth_type TEXT DEFAULT 'none',
            pricing TEXT DEFAULT 'free',
            version TEXT DEFAULT '1.0',
            health_status TEXT DEFAULT 'healthy',
            approved INTEGER DEFAULT 0,
            latency_ms REAL DEFAULT 0.0,
            success_count INTEGER DEFAULT 0,
            fail_count INTEGER DEFAULT 0,
            sha256 TEXT DEFAULT '',
            last_checked TEXT DEFAULT '',
            notes TEXT DEFAULT ''
        )"""
    )
        c.execute(
            """CREATE VIRTUAL TABLE IF NOT EXISTS apis_fts USING fts5(
                api_id UNINDEXED,
                name,
                category,
                country,
                language,
                notes
            )"""
        )
        c.commit()
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def ensure_seeded() -> None:
    with _lock, _conn() as c:
        cnt = c.execute("SELECT COUNT(*) FROM apis").fetchone()[0]
        if cnt == 0:
            for item in SEED_APIS:
                _upsert_api(c, item)
            c.commit()


def _is_safe_public_url(url: str) -> bool:
    try:
        u = urllib.parse.urlparse(url.strip())
        if u.scheme != "https" or not u.hostname:
            return False
        host = u.hostname.lower()
        if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
            return False
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False
        except ValueError:
            pass
        return True
    except Exception:
        return False


def _upsert_api(c: sqlite3.Connection, item: dict[str, Any]) -> bool:
    base_url = str(item.get("base_url") or "").strip().rstrip("/")
    if not _is_safe_public_url(base_url):
        return False
    name = str(item.get("name") or base_url).strip()[:120]
    sha = hashlib.sha256(json.dumps(item, sort_keys=True, default=str).encode("utf-8")).hexdigest()[:16]
    existing = c.execute("SELECT id, sha256 FROM apis WHERE base_url = ?", (base_url,)).fetchone()
    now_str = time.strftime("%Y-%m-%d %H:%M:%S")
    if existing:
        if existing[1] == sha:
            return False
        c.execute(
            """UPDATE apis SET name=?, source_repo=?, openapi_url=?, category=?, country=?, language=?,
               auth_type=?, pricing=?, version=?, sha256=?, last_checked=?, notes=? WHERE id=?""",
            (
                name,
                str(item.get("source_repo") or ""),
                str(item.get("openapi_url") or ""),
                str(item.get("category") or "general"),
                str(item.get("country") or "Global"),
                str(item.get("language") or "en"),
                str(item.get("auth_type") or "none"),
                str(item.get("pricing") or "free"),
                str(item.get("version") or "1.0"),
                sha,
                now_str,
                str(item.get("notes") or "")[:300],
                existing[0],
            ),
        )
        c.execute("DELETE FROM apis_fts WHERE api_id = ?", (existing[0],))
        c.execute(
            "INSERT INTO apis_fts (api_id, name, category, country, language, notes) VALUES (?, ?, ?, ?, ?, ?)",
            (existing[0], name, str(item.get("category") or ""), str(item.get("country") or ""), str(item.get("language") or ""), str(item.get("notes") or "")),
        )
        return True

    cur = c.execute(
        """INSERT INTO apis (name, source_repo, base_url, openapi_url, category, country, language,
           auth_type, pricing, version, health_status, approved, sha256, last_checked, notes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            name,
            str(item.get("source_repo") or ""),
            base_url,
            str(item.get("openapi_url") or ""),
            str(item.get("category") or "general"),
            str(item.get("country") or "Global"),
            str(item.get("language") or "en"),
            str(item.get("auth_type") or "none"),
            str(item.get("pricing") or "free"),
            str(item.get("version") or "1.0"),
            str(item.get("health_status") or "healthy"),
            int(item.get("approved", 0)),
            sha,
            now_str,
            str(item.get("notes") or "")[:300],
        ),
    )
    aid = cur.lastrowid
    c.execute(
        "INSERT INTO apis_fts (api_id, name, category, country, language, notes) VALUES (?, ?, ?, ?, ?, ?)",
        (aid, name, str(item.get("category") or ""), str(item.get("country") or ""), str(item.get("language") or ""), str(item.get("notes") or "")),
    )
    return True


def parse_openapi_spec(spec_or_url: dict[str, Any] | str) -> dict[str, Any]:
    """Safely parse an OpenAPI 3.x / Swagger 2.0 JSON spec (no code execution)."""
    if isinstance(spec_or_url, str):
        if not _is_safe_public_url(spec_or_url):
            return {"ok": False, "error": "Unsafe or non-HTTPS OpenAPI URL"}
        req = urllib.request.Request(spec_or_url, headers={"User-Agent": "AYAT-APIHub/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            spec = json.loads(resp.read().decode("utf-8"))
    else:
        spec = spec_or_url

    if not isinstance(spec, dict):
        return {"ok": False, "error": "Invalid OpenAPI JSON"}

    info = spec.get("info") or {}
    servers = spec.get("servers") or []
    base_url = ""
    if servers and isinstance(servers[0], dict):
        base_url = str(servers[0].get("url") or "")
    elif spec.get("host"):
        base_url = f"https://{spec['host']}{spec.get('basePath', '')}"

    paths = list((spec.get("paths") or {}).keys())[:25]
    sec = spec.get("components", {}).get("securitySchemes") or spec.get("securityDefinitions") or {}
    auth_type = "none" if not sec else ("oauth2" if any("oauth" in k.lower() for k in sec) else "apiKey")
    return {
        "ok": True,
        "title": str(info.get("title") or "Unnamed API"),
        "version": str(info.get("version") or "1.0"),
        "description": str(info.get("description") or "")[:240],
        "base_url": base_url,
        "auth_type": auth_type,
        "endpoints_count": len(spec.get("paths") or {}),
        "sample_paths": paths,
    }


def discover_github_apis(query: str = "public apis openapi", limit: int = 8) -> dict[str, Any]:
    """Search GitHub for reputable public APIs and index safe metadata."""
    ensure_seeded()
    q = urllib.parse.quote_plus(query.strip())
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page={max(1, min(15, limit))}"
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AYAT-APIHub/1.0", "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return {"ok": False, "error": str(e), "discovered": 0}

    added = 0
    found: list[dict[str, Any]] = []
    with _lock, _conn() as c:
        for repo in data.get("items") or []:
            homepage = str(repo.get("homepage") or "").strip()
            html_url = str(repo.get("html_url") or "").strip()
            target_url = homepage if _is_safe_public_url(homepage) else html_url
            if not _is_safe_public_url(target_url):
                continue
            topics = repo.get("topics") or []
            cat = str(topics[0]) if topics else "developer"
            item = {
                "name": str(repo.get("name") or ""),
                "source_repo": str(repo.get("full_name") or ""),
                "base_url": target_url,
                "category": cat,
                "country": "Global",
                "language": str(repo.get("language") or "multi"),
                "auth_type": "none",
                "pricing": "free",
                "approved": 0,  # Requires validation/approval before active invocation
                "notes": str(repo.get("description") or "")[:240],
            }
            if _upsert_api(c, item):
                added += 1
            found.append({"name": item["name"], "repo": item["source_repo"], "stars": repo.get("stargazers_count", 0), "url": target_url})
        c.commit()

    audit_event("api_hub_discover", {"query": query, "added": added, "seen": len(found)})
    return {"ok": True, "added": added, "seen": len(found), "items": found, "wrapped": wrap_untrusted("github_apis", json.dumps(found[:4]))}


def search_apis(query: str = "", limit: int = 15) -> list[dict[str, Any]]:
    ensure_seeded()
    q = re.sub(r"[^\w\s]", " ", str(query or "")).strip()
    with _conn() as c:
        if not q:
            rows = c.execute(
                """SELECT id, name, base_url, category, country, language, auth_type, pricing, health_status, approved, latency_ms, notes
                   FROM apis ORDER BY approved DESC, (pricing='free') DESC, latency_ms ASC LIMIT ?""",
                (limit,),
            ).fetchall()
        else:
            rows = c.execute(
                """SELECT a.id, a.name, a.base_url, a.category, a.country, a.language, a.auth_type, a.pricing, a.health_status, a.approved, a.latency_ms, a.notes
                   FROM apis_fts f JOIN apis a ON a.id = f.api_id
                   WHERE apis_fts MATCH ?
                   ORDER BY a.approved DESC, (a.pricing='free') DESC, a.latency_ms ASC LIMIT ?""",
                (q, limit),
            ).fetchall()
    return [
        {
            "id": r[0], "name": r[1], "base_url": r[2], "category": r[3], "country": r[4],
            "language": r[5], "auth_type": r[6], "pricing": r[7], "health_status": r[8],
            "approved": bool(r[9]), "latency_ms": r[10], "notes": r[11],
        }
        for r in rows
    ]


def approve_api(api_id: int, approved: bool = True) -> dict[str, Any]:
    with _lock, _conn() as c:
        row = c.execute("SELECT base_url FROM apis WHERE id = ?", (api_id,)).fetchone()
        if not row:
            return {"ok": False, "error": "API ID not found"}
        if approved and not _is_safe_public_url(row[0]):
            return {"ok": False, "error": "Unsafe URL blocked from approval"}
        c.execute("UPDATE apis SET approved = ? WHERE id = ?", (1 if approved else 0, api_id))
        c.commit()
    audit_event("api_hub_approve", {"api_id": api_id, "approved": approved})
    return {"ok": True, "api_id": api_id, "approved": approved}


def select_best_api(capability_query: str, require_free: bool = True, require_approved: bool = True) -> list[dict[str, Any]]:
    cands = search_apis(capability_query, limit=10)
    out = []
    for c in cands:
        if require_approved and not c["approved"]:
            continue
        if require_free and c["pricing"] != "free":
            continue
        if c["health_status"] == "deprecated":
            continue
        out.append(c)
    return out


def _check_rate_limit(base_url: str) -> bool:
    now = time.monotonic()
    with _lock:
        hist = [t for t in _rate_buckets.get(base_url, []) if now - t < 60.0]
        if len(hist) >= _RATE_LIMIT_PER_MIN:
            _rate_buckets[base_url] = hist
            return False
        hist.append(now)
        _rate_buckets[base_url] = hist
        return True


def invoke_api_with_fallback(capability_query: str, path: str = "", timeout: float = 8.0) -> dict[str, Any]:
    """Select ranked approved APIs, enforce rate limit + cache, and fallback on failure."""
    from core.security_hub import tool_execution_blocked
    if tool_execution_blocked():
        return {"ok": False, "error": "Emergency stop is active."}
    cands = select_best_api(capability_query, require_free=True, require_approved=True)
    if not cands:
        return {"ok": False, "error": f"No approved free API found for '{capability_query}'."}

    clean_path = "/" + path.lstrip("/") if path else ""
    cache_key = f"{capability_query}:{clean_path}"
    now = time.monotonic()
    if cache_key in _resp_cache:
        ts, cached = _resp_cache[cache_key]
        if now - ts < _CACHE_TTL_SEC:
            return {**cached, "cached": True}

    errors: list[str] = []
    for api in cands:
        if tool_execution_blocked():
            return {"ok": False, "error": "Emergency stop is active."}
        base = api["base_url"]
        if not _check_rate_limit(base):
            errors.append(f"{api['name']}: rate limited")
            continue
        url = f"{base}{clean_path}"
        if not _is_safe_public_url(url):
            errors.append(f"{api['name']}: unsafe url")
            continue
        t0 = time.perf_counter()
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "AYAT-APIHub/1.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            dt_ms = round((time.perf_counter() - t0) * 1000, 1)
            with _lock, _conn() as c:
                c.execute(
                    "UPDATE apis SET health_status='healthy', latency_ms=?, success_count=success_count+1, last_checked=? WHERE id=?",
                    (dt_ms, time.strftime("%Y-%m-%d %H:%M:%S"), api["id"]),
                )
                c.commit()
            res = {"ok": True, "api": api["name"], "url": url, "latency_ms": dt_ms, "cached": False, "wrapped": wrap_untrusted("api_hub", raw[:1500])}
            if len(_resp_cache) >= _CACHE_MAX:
                _resp_cache.pop(next(iter(_resp_cache)))
            _resp_cache[cache_key] = (time.monotonic(), res)
            return res
        except Exception as e:
            errors.append(f"{api['name']}: {e}")
            with _lock, _conn() as c:
                c.execute(
                    "UPDATE apis SET fail_count=fail_count+1, health_status=CASE WHEN fail_count>=2 THEN 'degraded' ELSE health_status END, last_checked=? WHERE id=?",
                    (time.strftime("%Y-%m-%d %H:%M:%S"), api["id"]),
                )
                c.commit()

    return {"ok": False, "error": "All candidate APIs failed", "details": errors}


def sync_worldwide_apis(force: bool = False) -> dict[str, Any]:
    ensure_seeded()
    state = {}
    try:
        if STATE_FILE.exists():
            state = json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        pass
    now = int(time.time())
    if not force and (now - int(state.get("last_sync", 0))) < SYNC_INTERVAL_SEC:
        return {"ok": True, "skipped": True, "message": "API Hub synced within the last 24 hours."}

    res = discover_github_apis("public apis openapi", limit=6)
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({"last_sync": now, "last_result": {"ok": res.get("ok"), "added": res.get("added", 0)}}, indent=2), encoding="utf-8")
    return res


_SCHEDULER_STOP = threading.Event()


def start_api_hub_scheduler(log_fn: Optional[Callable[[str], None]] = None) -> None:
    _SCHEDULER_STOP.clear()

    def _loop():
        time.sleep(8.0)
        while not _SCHEDULER_STOP.is_set():
            try:
                r = sync_worldwide_apis(force=False)
                if log_fn and r.get("added"):
                    log_fn(f"SYS: API Hub discovered {r['added']} new public APIs.")
            except Exception:
                pass
            _SCHEDULER_STOP.wait(timeout=3600.0)

    threading.Thread(target=_loop, name="ayat-apihub-sync", daemon=True).start()
