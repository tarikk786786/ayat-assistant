"""
core/nearby_alerts.py — Selected-city weather (Open-Meteo / OSM), nearby places,
and official advisory discovery with permission gating, deduplication, and quiet hours.
"""
from __future__ import annotations

import json
import os
import tempfile
import threading
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from core.security_hub import is_emergency_stopped, is_permitted

from core.paths import data_dir

BASE_DIR = data_dir()
ALERTS_CFG_FILE = BASE_DIR / "config" / "nearby_alerts.json"
_alerts_lock = threading.RLock()
DEFAULT_SOURCES = ("weather", "news", "youtube", "instagram", "facebook", "rsshub")
_recent_weather: dict[str, Any] | None = None
_weather_lock = threading.Lock()


def get_alerts_config() -> dict[str, Any]:
    default = {
        "city": "Balasore",
        "country": "India",
        "sources": list(DEFAULT_SOURCES),
        "quiet_start_hour": 23,
        "quiet_end_hour": 7,
        "seen_ids": [],
        "youtube_channels": [
            {"name": "OTV (Odisha TV)", "channel_id": "UCCgLMMp4lv7fSD2sBz1Ai6Q"},
            {"name": "Kanak News Odisha", "channel_id": "UC90RW5ZmBBqp4r2QIQxfACA"},
        ],
    }
    try:
        if ALERTS_CFG_FILE.exists():
            raw = json.loads(ALERTS_CFG_FILE.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                default.update(raw)
    except Exception:
        pass
    return default


def save_alerts_config(cfg: dict[str, Any]) -> None:
    ALERTS_CFG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with _alerts_lock:
        fd, tmp = tempfile.mkstemp(dir=ALERTS_CFG_FILE.parent, suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(cfg, out, indent=2)
            os.replace(tmp, ALERTS_CFG_FILE)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)


def update_alerts_selection(city: str, sources: list[str]) -> None:
    if not city.strip() or not sources or not set(sources).issubset(DEFAULT_SOURCES):
        raise ValueError("A city and at least one supported source are required.")
    with _alerts_lock:
        cfg = get_alerts_config()
        cfg.update(city=city.strip(), sources=list(sources))
        save_alerts_config(cfg)


def in_quiet_hours(cfg: dict[str, Any] | None = None) -> bool:
    c = cfg or get_alerts_config()
    hr = time.localtime().tm_hour
    start, end = int(c.get("quiet_start_hour", 23)), int(c.get("quiet_end_hour", 7))
    if start > end:
        return hr >= start or hr < end
    return start <= hr < end


def geocode_city(city: str) -> dict[str, Any]:
    q = urllib.parse.quote_plus(city.strip())
    req = urllib.request.Request(
        f"https://nominatim.openstreetmap.org/search?q={q}&format=json&limit=1",
        headers={"User-Agent": "AYAT-Nearby/1.0"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not data:
        return {"ok": False, "error": f"City not found: {city}"}
    return {
        "ok": True,
        "name": data[0].get("display_name", city),
        "lat": float(data[0]["lat"]),
        "lon": float(data[0]["lon"]),
    }


def get_recent_city_weather(max_age_sec: int = 3600) -> dict[str, Any] | None:
    """Read existing weather only, with permission, city match and freshness. No network."""
    if not is_permitted("location_monitoring_enabled"):
        return None
    city = str(get_alerts_config().get("city") or "").strip().casefold()
    with _weather_lock:
        rec = dict(_recent_weather or {})
    if rec.get("city", "").casefold() != city or not 0 <= time.monotonic() - rec.get("_observed", -1) <= max_age_sec:
        return None
    return rec


def fetch_city_weather(city: str | None = None) -> dict[str, Any]:
    global _recent_weather
    cfg = get_alerts_config()
    target = (city or cfg.get("city") or "Kolkata").strip()
    try:
        geo = geocode_city(target)
        if not geo.get("ok"):
            return geo
        url = (
            f"https://api.open-meteo.com/v1/forecast?latitude={geo['lat']}&longitude={geo['lon']}"
            "&current=temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m"
            "&daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max&timezone=auto"
        )
        req = urllib.request.Request(url, headers={"User-Agent": "AYAT-Nearby/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            w = json.loads(resp.read().decode("utf-8"))
        cur = w.get("current") or {}
        daily = w.get("daily") or {}
        result = {
            "ok": True,
            "city": target,
            "location": geo["name"],
            "temp_c": cur.get("temperature_2m"),
            "feels_like_c": cur.get("apparent_temperature"),
            "humidity_pct": cur.get("relative_humidity_2m"),
            "wind_kmh": cur.get("wind_speed_10m"),
            "today_max_c": (daily.get("temperature_2m_max") or [None])[0],
            "today_min_c": (daily.get("temperature_2m_min") or [None])[0],
            "rain_prob_pct": (daily.get("precipitation_probability_max") or [None])[0],
            "source": "Open-Meteo + OpenStreetMap",
        }
        if is_permitted("location_monitoring_enabled"):
            with _weather_lock:
                _recent_weather = {**result, "_observed": time.monotonic()}
        return result
    except Exception as e:
        return {"ok": False, "error": str(e)}


def check_nearby_status(city: str | None = None) -> dict[str, Any]:
    if not is_permitted("location_monitoring_enabled"):
        return {
            "ok": False,
            "permission_required": "location_monitoring_enabled",
            "error": "Location monitoring is disabled in Security & Permissions. Enable it to monitor local weather & alerts.",
        }
    weather = fetch_city_weather(city)
    return {
        "ok": weather.get("ok", False),
        "weather": weather,
        "quiet_hours_active": in_quiet_hours(),
        "advisory_note": "Official NDMA/IMD emergency feeds require live internet; no unverified alerts fabricated.",
    }


def detect_current_city_if_permitted() -> str | None:
    """Detect approximate city only when location_monitoring_enabled is permitted."""
    if not is_permitted("location_monitoring_enabled"):
        return None
    try:
        req = urllib.request.Request("https://ipapi.co/json/", headers={"User-Agent": "AYAT-Nearby/1.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        city = str(data.get("city") or "").strip()
        return city or None
    except Exception:
        return None


_CLICKBAIT_RE = re.compile(r"(sponsored|advertisement|promo code|buy now|shocking|you won't believe)", re.I)
_URGENT_RE = re.compile(r"(alert|warning|breaking|urgent|emergency|traffic|flood|storm|rain|cyclone|strike|advisory|closed)", re.I)


def fetch_nearby_news_and_alerts(
    city: str | None = None,
    limit: int = 5,
    sources: set[str] | list[str] | tuple[str, ...] | None = None,
) -> dict[str, Any]:
    """Location-aware smart feed: weather warnings, breaking/urgent local news,
    and public YouTube/Facebook/Instagram updates. Deduplicates, filters clickbait,
    and hides empty or unselected sections automatically."""
    from core.discovery_engine import fetch_rss_feed, search_web_ddg
    from core.security_hub import wrap_untrusted

    cfg = get_alerts_config()
    active = {str(s).lower() for s in (sources if sources is not None else cfg.get("sources", DEFAULT_SOURCES))} & set(DEFAULT_SOURCES)
    saved_city = str(cfg.get("city") or "").strip()
    target = (city or saved_city or detect_current_city_if_permitted() or "Balasore").strip()
    weather = fetch_city_weather(target) if "weather" in active else {"ok": False, "skipped": True}

    headlines: list[dict[str, str]] = []
    if "news" in active:
        # 1. Local-first RSS: alias Balasore/Baleshwar, then Odisha if sparse
        alias = "Balasore OR Baleshwar" if target.lower() in {"balasore", "baleshwar"} else target
        queries = [f"{alias} breaking OR alert OR traffic OR weather OR news"]
        if target.lower() in {"balasore", "baleshwar"}:
            queries.append("Odisha breaking OR alert OR Balasore news")
        seen_titles: set[str] = set()
        for q_str in queries:
            if len(headlines) >= limit:
                break
            q_enc = urllib.parse.quote_plus(q_str)
            rss_url = f"https://news.google.com/rss/search?q={q_enc}&hl=en-IN&gl=IN&ceid=IN:en"
            news_res = fetch_rss_feed(rss_url, limit=limit + 4)
            for h in (news_res.get("entries") or []):
                t = (h.get("title") or "").strip()
                key = re.sub(r"[^\w]", "", t.lower())[:48]
                if not t or key in seen_titles or _CLICKBAIT_RE.search(t):
                    continue
                seen_titles.add(key)
                h["urgent"] = False  # RSS keywords never establish an official warning
                headlines.append(h)
        headlines.sort(key=lambda x: (not x.get("urgent", False)))
        headlines = headlines[:limit]

    # 2. Public YouTube (official zero-OAuth channel RSS + DDG) / Facebook / Instagram updates
    yt_items: list[dict[str, str]] = []
    if "youtube" in active:
        for ch in (cfg.get("youtube_channels") or [])[:4]:
            cid = str(ch.get("channel_id") or "").strip()
            cname = str(ch.get("name") or "YouTube").strip()
            if not cid:
                continue
            try:
                f = fetch_rss_feed(f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}", limit=2)
                for e in (f.get("entries") or []):
                    yt_items.append({"title": f"[{cname}] {e.get('title', '')}", "url": e.get("link", "")})
            except Exception:
                pass
        if len(yt_items) < 3:
            yt_items.extend(search_web_ddg(f"site:youtube.com {target} breaking news", limit=3).get("results") or [])
    ig_items = (search_web_ddg(f"site:instagram.com {target} alert OR news", limit=2).get("results") or []) if "instagram" in active else []
    fb_items = (search_web_ddg(f"site:facebook.com {target} traffic OR alert", limit=2).get("results") or []) if "facebook" in active else []

    # 3. RSSHub configured routes (connected directly into awareness pipeline)
    rsshub_items: list[dict[str, str]] = []
    rsshub_routes = list(cfg.get("rsshub_routes") or []) if "rsshub" in active else []
    for route in rsshub_routes[:5]:
        r_str = str(route or "").strip()
        if not r_str:
            continue
        r_res = fetch_rsshub_route(r_str, limit=3)
        if r_res.get("ok"):
            for e in (r_res.get("entries") or []):
                t = str(e.get("title") or "").strip()
                if t and not _CLICKBAIT_RE.search(t):
                    rsshub_items.append({"title": t, "url": str(e.get("link") or ""), "route": r_str})

    sections: list[str] = [f"📍 {target.upper()} · {time.strftime('%I:%M %p').lstrip('0')}"]

    if weather.get("ok"):
        rain = weather.get("rain_prob_pct")
        warn = " · elevated forecast rain probability" if isinstance(rain, (int, float)) and rain >= 60 else ""
        sections.append(
            f"🌦 WEATHER: {weather.get('temp_c')}°C (feels {weather.get('feels_like_c')}°C), "
            f"Humidity {weather.get('humidity_pct')}%, Rain {rain}%{warn}"
        )

    if headlines:
        block = ["📰 LOCAL NEWS REPORTS (not verified emergency warnings):"]
        for idx, h in enumerate(headlines, 1):
            tag = "[URGENT] " if h.get("urgent") else ""
            block.append(f"  {idx}. {tag}{h.get('title', '')}\n     {h.get('link', '')}")
        sections.append("\n".join(block))

    if yt_items:
        sections.append("▶ YOUTUBE:\n" + "\n".join(f"  • {it.get('title','')} — {it.get('url','')}" for it in yt_items))
    if fb_items:
        sections.append("📘 FACEBOOK:\n" + "\n".join(f"  • {it.get('title','')} — {it.get('url','')}" for it in fb_items))
    if ig_items:
        sections.append("📸 INSTAGRAM:\n" + "\n".join(f"  • {it.get('title','')} — {it.get('url','')}" for it in ig_items))

    if rsshub_items:
        sections.append("RSSHUB:\n" + "\n".join(f"  • {item['title']} — {item['url']}" for item in rsshub_items))
    counts = {"news": len(headlines), "youtube": len(yt_items), "facebook": len(fb_items),
              "instagram": len(ig_items), "rsshub": len(rsshub_items)}
    empty = [name for name, count in counts.items() if name in active and not count]
    if "weather" in active and not weather.get("ok"):
        empty.append("weather")
    if empty:
        sections.append("No verified live results returned: " + ", ".join(empty) +
                        ". A source may be empty, unavailable or unconfigured.")
    digest = "\n\n".join(sections)
    # Persist deduplicated items to SQLite awareness store
    to_store: list[dict[str, Any]] = []
    for h in headlines:
        to_store.append({
            "tier": "local" if ("balasore" in (h.get("title", "").lower()) or "baleshwar" in (h.get("title", "").lower())) else "state",
            "category": "news",
            "title": h.get("title", ""),
            "url": h.get("link", ""),
            "source": h.get("source", "Google News"),
            "urgency": 2 if h.get("urgent") else 1,
        })
    for y in yt_items:
        to_store.append({"tier": "social", "category": "youtube", "title": y.get("title", ""), "url": y.get("url", ""), "source": "YouTube RSS", "urgency": 1})
    for f in fb_items:
        to_store.append({"tier": "social", "category": "facebook", "title": f.get("title", ""), "url": f.get("url", ""), "source": "Facebook Public", "urgency": 1})
    for g in ig_items:
        to_store.append({"tier": "social", "category": "instagram", "title": g.get("title", ""), "url": g.get("url", ""), "source": "Instagram Public", "urgency": 1})
    for rh in rsshub_items:
        to_store.append({"tier": "rsshub", "category": "rsshub", "title": rh.get("title", ""), "url": rh.get("url", ""), "source": f"RSSHub:{rh.get('route', '')}", "urgency": 1})
    new_urgent = _store_awareness_items(to_store)

    return {
        "ok": bool(weather.get("ok") or any(counts.values())),
        "city": target,
        "weather": weather,
        "empty_or_unavailable_sources": empty,
        "headlines": headlines,
        "youtube": yt_items,
        "facebook": fb_items,
        "instagram": ig_items,
        "rsshub": rsshub_items,
        "new_urgent_count": len(new_urgent),
        "new_urgent": new_urgent,
        "digest": digest,
        "wrapped": wrap_untrusted("nearby_news_digest", digest),
    }


# ── SQLite Hyperlocal Awareness Store + RSSHub + Adaptive Monitor ───────────

AWARENESS_DB = BASE_DIR / "memory" / "awareness.db"


def _db_conn():
    import sqlite3
    AWARENESS_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(AWARENESS_DB), timeout=5.0)
    con.execute(
        """CREATE TABLE IF NOT EXISTS awareness_items (
            hash_id TEXT PRIMARY KEY,
            tier TEXT,
            category TEXT,
            title TEXT,
            url TEXT,
            source TEXT,
            urgency INTEGER DEFAULT 1,
            read_flag INTEGER DEFAULT 0,
            notified_flag INTEGER DEFAULT 0,
            fetched_at INTEGER
        )"""
    )
    con.execute(
        """CREATE TABLE IF NOT EXISTS source_health (
            url TEXT PRIMARY KEY,
            status TEXT,
            last_ok INTEGER DEFAULT 0,
            fail_count INTEGER DEFAULT 0,
            last_error TEXT DEFAULT ''
        )"""
    )
    con.commit()
    return con


def _record_source_health(url: str, ok: bool, err: str = "") -> None:
    con = None
    try:
        con = _db_conn()
        now = int(time.time())
        if ok:
            con.execute(
                "INSERT INTO source_health(url,status,last_ok,fail_count,last_error) VALUES(?,?,?,?,?) "
                "ON CONFLICT(url) DO UPDATE SET status='ok', last_ok=?, fail_count=0, last_error=''",
                (url, "ok", now, 0, "", now),
            )
        else:
            con.execute(
                "INSERT INTO source_health(url,status,last_ok,fail_count,last_error) VALUES(?,?,?,?,?) "
                "ON CONFLICT(url) DO UPDATE SET status='degraded', fail_count=fail_count+1, last_error=?",
                (url, "degraded", 0, 1, err[:200], err[:200]),
            )
        con.commit()
    except Exception:
        pass
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass


def fetch_rsshub_route(route: str, limit: int = 5) -> dict[str, Any]:
    """Fetch a route from configured RSSHub instance; degrades cleanly if offline."""
    from core.discovery_engine import fetch_rss_feed
    from memory.config_manager import load_api_keys

    cfg = load_api_keys()
    base = str(cfg.get("rsshub_url") or get_alerts_config().get("rsshub_url") or "").strip().rstrip("/")
    if not base:
        return {"ok": False, "state": "NOT CONFIGURED", "entries": []}
    full_url = f"{base}/{route.lstrip('/')}"
    res = fetch_rss_feed(full_url, limit=limit)
    _record_source_health(full_url, bool(res.get("ok")), str(res.get("error") or ""))
    return res


def _store_awareness_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    import hashlib
    newly_urgent: list[dict[str, Any]] = []
    if not items:
        return newly_urgent
    con = None
    try:
        con = _db_conn()
        now = int(time.time())
        for it in items:
            title = str(it.get("title") or "").strip()
            if not title:
                continue
            key = re.sub(r"[^\w]", "", title.lower())[:64]
            hid = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
            exists = con.execute("SELECT 1 FROM awareness_items WHERE hash_id=?", (hid,)).fetchone()
            if exists:
                continue
            urg = int(it.get("urgency", 1))
            con.execute(
                "INSERT INTO awareness_items(hash_id,tier,category,title,url,source,urgency,read_flag,notified_flag,fetched_at) "
                "VALUES(?,?,?,?,?,?,?,0,0,?)",
                (hid, it.get("tier", "local"), it.get("category", "news"), title, it.get("url", ""), it.get("source", ""), urg, now),
            )
            if urg >= 2:
                newly_urgent.append({"hash_id": hid, "title": title, "url": it.get("url", "")})
        con.commit()
    except Exception:
        pass
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass
    return newly_urgent


def list_awareness_items(unread_only: bool = False, limit: int = 25) -> list[dict[str, Any]]:
    con = None
    try:
        con = _db_conn()
        q = "SELECT hash_id,tier,category,title,url,source,urgency,read_flag,fetched_at FROM awareness_items "
        if unread_only:
            q += "WHERE read_flag=0 "
        q += "ORDER BY urgency DESC, fetched_at DESC LIMIT ?"
        rows = con.execute(q, (limit,)).fetchall()
        return [
            {
                "hash_id": r[0], "tier": r[1], "category": r[2], "title": r[3],
                "url": r[4], "source": r[5], "urgency": r[6], "read": bool(r[7]), "fetched_at": r[8],
            }
            for r in rows
        ]
    except Exception:
        return []
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass


def mark_all_awareness_read() -> dict[str, Any]:
    con = None
    try:
        con = _db_conn()
        cur = con.execute("UPDATE awareness_items SET read_flag=1 WHERE read_flag=0")
        con.commit()
        cnt = cur.rowcount
        return {"ok": True, "marked_read": cnt}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    finally:
        if con is not None:
            try:
                con.close()
            except Exception:
                pass


class AwarenessMonitor:
    """Adaptive background hyperlocal monitoring scheduler."""

    def __init__(self) -> None:
        import threading
        self._lock = threading.RLock()
        self._running = False
        self._paused = False
        self._stop_ev = threading.Event()
        self._last_sync = 0.0
        self._interval_sec = 900  # 15 minutes default
        self._thread = None
        self._sync_lock = threading.Lock()

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": self._running,
                "paused": self._paused,
                "interval_sec": self._interval_sec,
                "last_sync": int(self._last_sync),
                "quiet_hours": in_quiet_hours(),
                "unread_count": len(list_awareness_items(unread_only=True, limit=100)),
            }

    def set_interval(self, interval_sec: int) -> None:
        with self._lock:
            self._interval_sec = max(120, int(interval_sec))

    def start(self, interval_sec: int = 900) -> dict[str, Any]:
        import threading
        with self._lock:
            self._interval_sec = max(120, int(interval_sec))
            if self._running:
                return {"ok": True, "already_running": True}
            if self._thread is not None and self._thread.is_alive():
                return {"ok": False, "error": "Previous monitor is stopping; retry shortly."}
            if is_emergency_stopped():
                return {"ok": False, "error": "Emergency stop active"}
            self._stop_ev.clear()
            self._paused = False
            self._running = True
            self._thread = threading.Thread(target=self._loop, name="ayat-awareness-mon", daemon=True)
            self._thread.start()
            return {"ok": True, "running": True}

    def pause(self) -> dict[str, Any]:
        with self._lock:
            self._paused = True
            return {"ok": True, "paused": True}

    def resume(self) -> dict[str, Any]:
        with self._lock:
            self._paused = False
            return {"ok": True, "paused": False}

    def stop(self) -> dict[str, Any]:
        with self._lock:
            self._running = False
            self._stop_ev.set()
            return {"ok": True, "running": False}

    def sync_now(self, force: bool = False) -> dict[str, Any]:
        if is_emergency_stopped():
            return {"ok": False, "error": "Emergency stop active"}
        if not force and self._paused:
            return {"ok": False, "error": "Awareness monitor is paused"}
        if not self._sync_lock.acquire(blocking=False):
            return {"ok": False, "error": "Awareness sync already running"}
        try:
            return self._sync_once()
        finally:
            self._sync_lock.release()

    def _sync_once(self) -> dict[str, Any]:
        res = fetch_nearby_news_and_alerts(limit=5)
        self._last_sync = time.time()
        if res.get("new_urgent") and not in_quiet_hours() and not is_emergency_stopped() and not self._paused and not self._stop_ev.is_set():
            try:
                from core.ntfy_notifier import is_ntfy_configured, send_ntfy
                if is_ntfy_configured():
                    top = res["new_urgent"][0]
                    send_ntfy(f"AYAT {res.get('city', 'Local')} Alert", top["title"], priority="high")
            except Exception:
                pass
        return {"ok": bool(res.get("ok")), "city": res.get("city"), "empty_or_unavailable_sources": res.get("empty_or_unavailable_sources", []), "added": len(res.get("headlines", [])) + len(res.get("rsshub", [])), "new_urgent": len(res.get("new_urgent", []))}

    def _loop(self) -> None:
        while not self._stop_ev.is_set():
            if is_emergency_stopped():
                with self._lock:
                    self._running = False
                    self._stop_ev.set()
                break
            if not self._paused:
                if time.time() - self._last_sync >= self._interval_sec:
                    try:
                        self.sync_now()
                    except Exception:
                        pass
            self._stop_ev.wait(timeout=30.0)


AWARENESS_MONITOR = AwarenessMonitor()
