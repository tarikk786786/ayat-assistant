"""Lightweight, on-demand public IPTV playlist catalogue; no player or polling."""
from __future__ import annotations

import ipaddress
import re
import urllib.request
from urllib.parse import urlsplit

SOURCES = {
    "india": ("IPTV-org · India", "https://iptv-org.github.io/iptv/countries/in.m3u"),
    "free": ("Free-TV · Curated free-to-air", "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8"),
    "world": ("IPTV-org · Worldwide", "https://iptv-org.github.io/iptv/index.m3u"),
}
MAX_BYTES = 6 * 1024 * 1024
MAX_CHANNELS = 20000
_ATTR = re.compile(r'([\w-]+)="([^"]*)"')
_ADULT = re.compile(r'\b(?:adult|xxx|porn|18\+)\b', re.I)


def public_stream_url(value: str) -> bool:
    """Accept ordinary explicit web streams, not files, credentials or LAN literals."""
    try:
        p = urlsplit(value)
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            return False
        host = p.hostname.rstrip(".").lower()
        if host == "localhost" or host.endswith((".localhost", ".local")):
            return False
        try:
            return ipaddress.ip_address(host).is_global
        except ValueError:
            return "." in host and not host.isdigit()
    except ValueError:
        return False


def parse_playlist(text: str) -> list[dict[str, str]]:
    """Parse channel metadata only; never interpret playlist options as commands."""
    result, seen = [], set()
    pending = None
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#EXTINF:"):
            info = line[len("#EXTINF:"):]
            quoted = False
            cut = None
            for i, char in enumerate(info):
                if char == '"':
                    quoted = not quoted
                elif char == "," and not quoted:
                    cut = i
                    break
            pending = None
            if cut is None:
                continue
            attrs = dict(_ATTR.findall(info[:cut]))
            title = info[cut + 1:].strip()[:180]
            group = attrs.get("group-title", "").strip()[:120]
            if title and not _ADULT.search(title + " " + group):
                pending = {"title": title, "group": group}
            continue
        if not line or line.startswith("#"):
            continue
        if pending and len(line) <= 4096 and line not in seen and public_stream_url(line):
            seen.add(line)
            result.append({**pending, "url": line})
            if len(result) >= MAX_CHANNELS:
                break
        pending = None
    return result


def load_catalog(source: str) -> dict:
    from core.security_hub import is_emergency_stopped
    if is_emergency_stopped():
        return {"ok": False, "error": "Emergency stop is active."}
    if source not in SOURCES:
        return {"ok": False, "error": "Unknown TV source."}
    label, url = SOURCES[source]
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AYAT Public TV/1.0"})
        with urllib.request.urlopen(req, timeout=8) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            return {"ok": False, "error": "Playlist is too large; select another catalogue."}
        text = raw.decode("utf-8-sig", errors="replace")
        if not text.lstrip().startswith("#EXTM3U"):
            return {"ok": False, "error": "Provider did not return an M3U channel list."}
        rows = parse_playlist(text)
        if not rows:
            return {"ok": False, "error": "No suitable public channels found."}
        return {"ok": True, "source": label, "channels": rows}
    except Exception as exc:
        return {"ok": False, "error": f"Catalogue unavailable ({type(exc).__name__}). Retry or select another source."}


def filtered_channels(rows: list[dict], query: str, limit: int = 300) -> list[dict]:
    words = query.casefold().split()
    return [row for row in rows if all(w in (row["title"] + " " + row["group"]).casefold()
                                      for w in words)][:limit]
