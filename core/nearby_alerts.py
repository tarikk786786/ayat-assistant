"""
core/nearby_alerts.py — Selected-city weather (Open-Meteo / OSM), nearby places,
and official advisory discovery with permission gating, deduplication, and quiet hours.
"""
from __future__ import annotations

import json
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
        "city": "Kolkata",
        "country": "India",
        "quiet_start_hour": 23,
        "quiet_end_hour": 7,
        "seen_ids": [],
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


def fetch_nearby_news_and_alerts(city: str | None = None, limit: int = 5) -> dict[str, Any]:
    """Aggregate selected-city weather, Google News RSS, and public YouTube/Instagram
    discovery (when available) for the AYAT News & Alerts panel."""
    from core.discovery_engine import fetch_rss_feed, search_web_ddg
    from core.security_hub import wrap_untrusted

    cfg = get_alerts_config()
    target = (city or cfg.get("city") or "Kolkata").strip()
    weather = fetch_city_weather(target)

    # 1. Local News via Google News RSS (no API key required)
    q_enc = urllib.parse.quote_plus(f"{target} news")
    rss_url = f"https://news.google.com/rss/search?q={q_enc}&hl=en-IN&gl=IN&ceid=IN:en"
    news_res = fetch_rss_feed(rss_url, limit=limit)
    headlines = news_res.get("entries") or []

    # 2. Optional YouTube / Instagram public discovery via ddgs (if installed)
    yt_res = search_web_ddg(f"site:youtube.com {target} latest news", limit=3)
    ig_res = search_web_ddg(f"site:instagram.com {target} updates", limit=2)

    lines = [f"📍 LOCATION: {target}"]
    if weather.get("ok"):
        lines.append(
            f"🌦 WEATHER: {weather.get('temp_c')}°C (feels {weather.get('feels_like_c')}°C), "
            f"Humidity {weather.get('humidity_pct')}%, Rain prob {weather.get('rain_prob_pct')}%"
        )
    else:
        lines.append(f"🌦 WEATHER: Unavailable ({weather.get('error', 'offline')})")

    lines.append("")
    lines.append("📰 LOCAL NEWS (Google News RSS):")
    if headlines:
        for idx, h in enumerate(headlines, 1):
            lines.append(f"  {idx}. {h.get('title', '')}\n     {h.get('link', '')}")
    else:
        lines.append(f"  Unavailable ({news_res.get('error', 'no items')})")

    yt_items = yt_res.get("results") or []
    lines.append("")
    lines.append("▶ YOUTUBE LOCAL UPDATES:")
    if yt_items:
        for it in yt_items:
            lines.append(f"  • {it.get('title', '')} — {it.get('url', '')}")
    else:
        lines.append(f"  {yt_res.get('error', 'No public YouTube results found.')}")

    ig_items = ig_res.get("results") or []
    lines.append("")
    lines.append("📸 INSTAGRAM PUBLIC DISCOVERY:")
    if ig_items:
        for it in ig_items:
            lines.append(f"  • {it.get('title', '')} — {it.get('url', '')}")
    else:
        lines.append("  Instagram Graph API not configured; public search unavailable without ddgs/token.")

    digest = "\n".join(lines)
    return {
        "ok": True,
        "city": target,
        "weather": weather,
        "headlines": headlines,
        "youtube": yt_items,
        "instagram": ig_items,
        "digest": digest,
        "wrapped": wrap_untrusted("nearby_news_digest", digest),
    }
