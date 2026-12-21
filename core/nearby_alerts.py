"""
core/nearby_alerts.py — Selected-city weather (Open-Meteo / OSM), nearby places,
and official advisory discovery with permission gating, deduplication, and quiet hours.
"""
from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from core.security_hub import is_permitted

BASE_DIR = Path(__file__).resolve().parent.parent
ALERTS_CFG_FILE = BASE_DIR / "config" / "nearby_alerts.json"


def get_alerts_config() -> dict[str, Any]:
    default = {
        "city": "Balasore",
        "country": "India",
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
    ALERTS_CFG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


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


def fetch_city_weather(city: str | None = None) -> dict[str, Any]:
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
        return {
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

    active = {s.lower() for s in sources} if sources is not None else {"weather", "news", "youtube", "instagram", "facebook"}
    cfg = get_alerts_config()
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
                h["urgent"] = bool(_URGENT_RE.search(t))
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

    sections: list[str] = [f"📍 {target.upper()} · {time.strftime('%I:%M %p').lstrip('0')}"]

    if weather.get("ok"):
        rain = weather.get("rain_prob_pct")
        warn = " ⚠ HIGH RAIN/STORM RISK" if isinstance(rain, (int, float)) and rain >= 60 else ""
        sections.append(
            f"🌦 WEATHER: {weather.get('temp_c')}°C (feels {weather.get('feels_like_c')}°C), "
            f"Humidity {weather.get('humidity_pct')}%, Rain {rain}%{warn}"
        )

    if headlines:
        block = ["📰 BREAKING & LOCAL NEWS:"]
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

    digest = "\n\n".join(sections)
    return {
        "ok": True,
        "city": target,
        "weather": weather,
        "headlines": headlines,
        "youtube": yt_items,
        "facebook": fb_items,
        "instagram": ig_items,
        "digest": digest,
        "wrapped": wrap_untrusted("nearby_news_digest", digest),
    }
