"""
core/discovery_engine.py — Internet research, GitHub repository evaluation,
RSS/Atom feeds, and DuckDuckGo discovery with untrusted-content wrapping.
"""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

from core.security_hub import wrap_untrusted


def search_github_repos(query: str, limit: int = 5) -> dict[str, Any]:
    q = urllib.parse.quote_plus(str(query or "").strip())
    if not q:
        return {"ok": False, "error": "Empty GitHub query", "repos": []}
    url = f"https://api.github.com/search/repositories?q={q}&sort=stars&order=desc&per_page={max(1, min(10, limit))}"
    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "AYAT-Discovery/1.0", "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        repos = []
        for item in data.get("items") or []:
            lic = (item.get("license") or {}).get("spdx_id") or "Unknown"
            repos.append({
                "full_name": item.get("full_name", ""),
                "stars": item.get("stargazers_count", 0),
                "language": item.get("language") or "",
                "license": lic,
                "updated_at": item.get("updated_at", ""),
                "description": (item.get("description") or "")[:180],
                "url": item.get("html_url", ""),
            })
        return {
            "ok": True,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "repos": repos,
            "wrapped": wrap_untrusted("github_api", json.dumps(repos)),
        }
    except Exception as e:
        return {"ok": False, "error": str(e), "repos": []}


def search_web_ddg(query: str, limit: int = 5) -> dict[str, Any]:
    try:
        from ddgs import DDGS
        with DDGS() as ddgs:
            items = list(ddgs.text(query, max_results=limit))
        results = [
            {
                "title": x.get("title", ""),
                "url": x.get("href", ""),
                "snippet": (x.get("body") or "")[:240],
            }
            for x in items
        ]
        return {
            "ok": True,
            "source": "ddgs",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "results": results,
            "wrapped": wrap_untrusted("duckduckgo", json.dumps(results)),
        }
    except ImportError:
        # Zero-dependency fallback via Bing News / Google News RSS
        q_enc = urllib.parse.quote_plus(str(query or "").strip())
        rss = fetch_rss_feed(f"https://www.bing.com/news/search?q={q_enc}&format=rss", limit=limit)
        entries = rss.get("entries") or []
        results = [{"title": e.get("title", ""), "url": e.get("link", ""), "snippet": e.get("pubDate", "")} for e in entries]
        return {
            "ok": bool(results),
            "source": "bing_news_rss_fallback",
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "results": results,
            "wrapped": wrap_untrusted("rss_search", json.dumps(results)),
        }
    except Exception as e:
        return {"ok": False, "error": str(e), "results": []}


def fetch_rss_feed(feed_url: str, limit: int = 6) -> dict[str, Any]:
    try:
        req = urllib.request.Request(feed_url, headers={"User-Agent": "AYAT-FeedReader/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            xml_data = resp.read()
        root = ET.fromstring(xml_data)
        entries: list[dict[str, str]] = []
        for item in root.findall(".//item")[:limit]:
            entries.append({
                "title": (item.findtext("title") or "").strip(),
                "link": (item.findtext("link") or "").strip(),
                "pubDate": (item.findtext("pubDate") or "").strip(),
            })
        if not entries:
            ns = {"a": "http://www.w3.org/2005/Atom"}
            for ent in root.findall(".//a:entry", ns)[:limit]:
                link_el = ent.find("a:link", ns)
                entries.append({
                    "title": (ent.findtext("a:title", default="", namespaces=ns) or "").strip(),
                    "link": link_el.attrib.get("href", "") if link_el is not None else "",
                    "pubDate": (ent.findtext("a:updated", default="", namespaces=ns) or "").strip(),
                })
        return {"ok": True, "entries": entries, "wrapped": wrap_untrusted("rss", json.dumps(entries))}
    except Exception as e:
        return {"ok": False, "error": str(e), "entries": []}
