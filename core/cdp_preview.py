"""Read-only Chrome DevTools Protocol (CDP) viewport screenshot validator/client.

Ported from AYAT-Rev30-Windows-x64 `virtual/local-browser.mjs`.
Strictly loopback (`127.0.0.1`), explicit tab target ID, JPEG viewport clip capped
at 960x540 (512 KiB max). Never clicks, navigates, evaluates JS, or reads cookies.
"""
from __future__ import annotations

import base64
import json
import math
import re
import struct
from dataclasses import dataclass
from typing import Any

_TARGET_RE = re.compile(r"^[A-Za-z0-9_-]{1,100}$")
_B64_RE = re.compile(r"^[A-Za-z0-9+/]+={0,2}$")
_MAX_JPEG_BYTES = 512 * 1024
_MAX_B64_CHARS = 700_000
_MAX_MESSAGE_CHARS = 710_000


@dataclass(frozen=True)
class BrowserPreviewConfig:
    port: int
    target: str
    timeout_s: float = 3.0


def browser_config(port: int, target: str, *, timeout_s: float = 3.0) -> BrowserPreviewConfig:
    if type(port) is not int or not (1024 <= port <= 65535):
        raise ValueError("Numeric loopback CDP port (1024-65535) required.")
    if not isinstance(target, str) or not _TARGET_RE.match(target):
        raise ValueError("Explicit alphanumeric tab target ID required.")
    if not isinstance(timeout_s, (int, float)) or not (0.05 <= float(timeout_s) <= 5.0):
        raise ValueError("Timeout must be between 0.05 and 5.0 seconds.")
    return BrowserPreviewConfig(port=port, target=target, timeout_s=float(timeout_s))


def screenshot_clip(metrics: dict[str, Any]) -> dict[str, Any]:
    vp = metrics.get("cssVisualViewport") if isinstance(metrics, dict) else None
    if not isinstance(vp, dict):
        raise ValueError("Invalid browser viewport.")
    vals = [vp.get("pageX"), vp.get("pageY"), vp.get("clientWidth"), vp.get("clientHeight")]
    if not all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in vals):
        raise ValueError("Invalid browser viewport.")
    px, py, cw, ch = (float(v) for v in vals)
    if not (0 <= px < 1e7 and 0 <= py < 1e7 and cw >= 1 and ch >= 1):
        raise ValueError("Invalid browser viewport.")
    return {
        "x": px,
        "y": py,
        "width": min(960.0, cw),
        "height": min(540.0, ch),
        "scale": 1,
    }


def jpeg_dimensions(data: bytes) -> tuple[int, int]:
    if (
        not isinstance(data, (bytes, bytearray))
        or not (16 <= len(data) <= _MAX_JPEG_BYTES)
        or data[0] != 0xFF
        or data[1] != 0xD8
        or data[-2] != 0xFF
        or data[-1] != 0xD9
    ):
        raise ValueError("Invalid or oversized screenshot.")
    pos = 2
    end = len(data)
    while pos + 4 < end:
        if data[pos] != 0xFF:
            break
        pos += 1
        while pos < end and data[pos] == 0xFF:
            pos += 1
        if pos >= end:
            break
        marker = data[pos]
        pos += 1
        if marker in (0xD9, 0xDA) or pos + 2 > end:
            break
        seg_len = struct.unpack_from(">H", data, pos)[0]
        if seg_len < 2 or pos + seg_len > end:
            break
        if marker in (0xC0, 0xC1, 0xC2):
            if seg_len < 8:
                raise ValueError("Invalid screenshot dimensions.")
            height, width = struct.unpack_from(">HH", data, pos + 3)
            if not (1 <= width <= 1920 and 1 <= height <= 1080):
                raise ValueError("Screenshot pixel limit exceeded.")
            return width, height
        pos += seg_len
    raise ValueError("Screenshot dimensions missing.")


def decode_screenshot(data: str) -> dict[str, Any]:
    if (
        not isinstance(data, str)
        or not (0 < len(data) <= _MAX_B64_CHARS)
        or len(data) % 4 != 0
        or not _B64_RE.match(data)
    ):
        raise ValueError("Invalid screenshot response.")
    raw = base64.b64decode(data, validate=True)
    if base64.b64encode(raw).decode("ascii") != data:
        raise ValueError("Invalid screenshot encoding.")
    width, height = jpeg_dimensions(raw)
    return {"bytes": raw, "width": width, "height": height}


def capture_browser_sync(config: BrowserPreviewConfig) -> dict[str, Any]:
    """Capture one bounded read-only viewport JPEG over loopback CDP via `websockets`."""
    from websockets.sync.client import connect

    url = f"ws://127.0.0.1:{config.port}/devtools/page/{config.target}"

    def _recv_stage(ws, stage: int) -> dict[str, Any]:
        while True:
            msg = ws.recv(timeout=config.timeout_s)
            if not isinstance(msg, str) or len(msg) > _MAX_MESSAGE_CHARS:
                raise ValueError("Invalid browser response.")
            parsed = json.loads(msg)
            if not isinstance(parsed, dict):
                raise ValueError("Invalid browser response.")
            if "id" not in parsed and isinstance(parsed.get("method"), str):
                continue  # discard unsolicited CDP events
            if parsed.get("id") != stage or parsed.get("error") or not isinstance(parsed.get("result"), dict):
                raise ValueError("Browser response mismatch.")
            return parsed["result"]

    with connect(url, open_timeout=config.timeout_s, close_timeout=1.0, max_size=_MAX_MESSAGE_CHARS) as ws:
        ws.send(json.dumps({"id": 1, "method": "Page.getLayoutMetrics"}))
        clip = screenshot_clip(_recv_stage(ws, 1))
        ws.send(json.dumps({
            "id": 2,
            "method": "Page.captureScreenshot",
            "params": {
                "format": "jpeg",
                "quality": 60,
                "clip": clip,
                "fromSurface": True,
                "captureBeyondViewport": False,
            },
        }))
        res = _recv_stage(ws, 2)
        return decode_screenshot(str(res.get("data") or ""))
