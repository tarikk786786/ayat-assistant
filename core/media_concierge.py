"""
core/media_concierge.py — Honest movie, streaming, cinema, and structured booking
discovery (TMDB when configured, verified browser handoff with explicit approval).
Never fabricates prices, showtimes, or availability.
"""
from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

from memory.config_manager import load_api_keys


def search_movies(query: str) -> dict[str, Any]:
    q = str(query or "").strip()
    if not q:
        return {"ok": False, "error": "Please provide a movie title.", "results": []}

    cfg = load_api_keys()
    tmdb_key = str(cfg.get("tmdb_api_key") or "").strip()
    if not tmdb_key:
        enc = urllib.parse.quote_plus(q)
        return {
            "ok": True,
            "provider": "manual_handoff",
            "tmdb_configured": False,
            "results": [],
            "handoff_urls": {
                "JustWatch India": f"https://www.justwatch.com/in/search?q={enc}",
                "BookMyShow": f"https://in.bookmyshow.com/explore/home?q={enc}",
                "TMDB": f"https://www.themoviedb.org/search?query={enc}",
            },
            "note": (
                "TMDB API key is not configured in Connected Accounts / Config. "
                "No prices or showtimes are fabricated; verified search links provided for explicit browser opening."
            ),
        }

    try:
        enc = urllib.parse.quote_plus(q)
        req = urllib.request.Request(
            f"https://api.themoviedb.org/3/search/movie?api_key={tmdb_key}&query={enc}&region=IN",
            headers={"User-Agent": "AYAT-Media/1.0"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        movies = [
            {
                "id": m.get("id"),
                "title": m.get("title"),
                "release_date": m.get("release_date"),
                "rating": m.get("vote_average"),
                "overview": (m.get("overview") or "")[:200],
            }
            for m in (data.get("results") or [])[:5]
        ]
        return {"ok": True, "provider": "TMDB", "tmdb_configured": True, "results": movies}
    except Exception as e:
        return {"ok": False, "error": str(e), "results": []}
