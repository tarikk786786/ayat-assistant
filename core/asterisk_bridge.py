"""
core/asterisk_bridge.py — Self-hosted Asterisk PBX + AudioSocket + ARI bridge
for free two-way internet calling with Linphone Android & iOS.

Architecture:
- Extension 1001 (ayat_ai): Routed in Asterisk dialplan to AudioSocket TCP
  server (127.0.0.1:9092) inside AYAT.
- Extension 1002 (tarik_mobile): Tarik's Linphone Android & iOS SIP account
  (max_contacts=5, TLS/TCP/UDP over Tailscale or LAN).
- AudioSocket framing:
    0x00 = Hangup
    0x01 = 16-byte binary Call UUID
    0x02 = Silence
    0x03 = DTMF digit (1-byte ASCII)
    0x10 = 8kHz signed linear 16-bit mono PCM (320 bytes / 20ms)
    0x12 = 16kHz signed linear 16-bit mono PCM (640 bytes / 20ms)
    0xFF = Error
"""
from __future__ import annotations

import asyncio
import base64
import json
import logging
import secrets
import socket
import struct
import threading
import urllib.error
import urllib.parse
import urllib.request
import uuid
from array import array
from pathlib import Path
from typing import Any, Callable

try:
    import numpy as np
except Exception:
    np = None  # type: ignore

from memory.config_manager import load_api_keys

log = logging.getLogger("ayat.asterisk")

from core.paths import data_dir

BASE_DIR = data_dir()
ASTERISK_DIR = BASE_DIR / "config" / "asterisk"

KIND_HANGUP = 0x00
KIND_UUID = 0x01
KIND_SILENCE = 0x02
KIND_DTMF = 0x03
KIND_AUDIO_8K = 0x10
KIND_AUDIO_16K = 0x12
KIND_ERROR = 0xFF


def resample_pcm16(pcm_bytes: bytes, src_rate: int, dst_rate: int) -> bytes:
    """Linearly resample mono signed-16-bit PCM bytes between sample rates."""
    if not pcm_bytes or src_rate == dst_rate:
        return pcm_bytes
    if np is not None:
        arr = np.frombuffer(pcm_bytes, dtype=np.int16)
        if arr.size == 0:
            return b""
        dst_len = max(1, int(round(arr.size * dst_rate / float(src_rate))))
        x_old = np.linspace(0.0, 1.0, num=arr.size, endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=dst_len, endpoint=False)
        out = np.interp(x_new, x_old, arr.astype(np.float32))
        return np.clip(np.rint(out), -32768, 32767).astype(np.int16).tobytes()

    src = array("h")
    src.frombytes(pcm_bytes[: len(pcm_bytes) - (len(pcm_bytes) % 2)])
    n = len(src)
    if n == 0:
        return b""
    dst_len = max(1, int(round(n * dst_rate / float(src_rate))))
    dst = array("h")
    scale = (n - 1) / max(1, dst_len - 1) if dst_len > 1 else 0.0
    for i in range(dst_len):
        pos = i * scale
        i0 = int(pos)
        i1 = min(n - 1, i0 + 1)
        frac = pos - i0
        val = src[i0] + (src[i1] - src[i0]) * frac
        dst.append(max(-32768, min(32767, int(round(val)))))
    return dst.tobytes()


def pack_audiosocket_frame(kind: int, payload: bytes = b"") -> bytes:
    """Encode a single Asterisk AudioSocket wire frame."""
    return struct.pack("!BH", kind & 0xFF, len(payload)) + payload


async def read_audiosocket_frame(reader: asyncio.StreamReader) -> tuple[int, bytes] | None:
    """Read one AudioSocket frame from an asyncio StreamReader, or None on EOF."""
    try:
        header = await reader.readexactly(3)
    except (asyncio.IncompleteReadError, ConnectionError, OSError):
        return None
    kind, length = struct.unpack("!BH", header)
    if length == 0:
        return kind, b""
    try:
        payload = await reader.readexactly(length)
    except (asyncio.IncompleteReadError, ConnectionError, OSError):
        return None
    return kind, payload


class AudioSocketServer:
    """Asyncio TCP server bridging Asterisk AudioSocket <-> AYAT voice engine."""

    def __init__(self, host: str = "0.0.0.0", port: int = 9092) -> None:
        self.host = host
        self.port = port
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._server: asyncio.base_events.Server | None = None
        self._running = False
        self._active_writer: asyncio.StreamWriter | None = None
        self._active_uuid: str = ""
        self.active_call_id = None
        self._outbound_q: asyncio.Queue[bytes] | None = None
        self._inbound_cb: Callable[[bytes], None] | None = None
        self._dtmf_cb: Callable[[str], None] | None = None
        self._lock = threading.Lock()
        self._dtmf_buffer: list[str] = []

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def has_active_call(self) -> bool:
        return self._active_writer is not None

    def set_inbound_callback(self, cb: Callable[[bytes], None] | None) -> None:
        """Register callback receiving 16kHz mono PCM16 bytes from Linphone."""
        self._inbound_cb = cb

    def set_dtmf_callback(self, cb: Callable[[str], None] | None) -> None:
        self._dtmf_cb = cb

    def start(self) -> None:
        """Start the AudioSocket server on a lightweight daemon thread."""
        with self._lock:
            if self._running:
                return
            self._running = True
            self._thread = threading.Thread(
                target=self._run_loop, name="ayat-audiosocket", daemon=True
            )
            self._thread.start()

    def stop(self) -> None:
        with self._lock:
            self._running = False
            loop = self._loop
            srv = self._server
        if loop and srv:
            try:
                loop.call_soon_threadsafe(srv.close)
            except Exception:
                pass

    def push_outbound_24k(self, pcm24k: bytes) -> None:
        """Push 24kHz PCM16 from Gemini Live / Kokoro TTS to the active SIP call."""
        if not pcm24k or not self._loop or not self._outbound_q or not self._active_writer:
            return
        from core.call_manager import CALL_MANAGER
        if not CALL_MANAGER.owns_call(self.active_call_id) or not CALL_MANAGER.can_send_outbound_audio():
            return
        pcm8k = resample_pcm16(pcm24k, 24000, 8000)
        if not pcm8k:
            return
        # 320 bytes = 160 samples = 20ms at 8kHz mono PCM16
        for i in range(0, len(pcm8k), 320):
            chunk = pcm8k[i : i + 320]
            if len(chunk) < 320:
                chunk = chunk + b"\x00" * (320 - len(chunk))
            try:
                self._loop.call_soon_threadsafe(self._enqueue_frame, chunk, self.active_call_id)
            except Exception:
                break

    def clear_outbound(self) -> None:
        """Immediately cancel queued outbound audio (barge-in / hold / hangup)."""
        if not self._loop or not self._outbound_q:
            return
        try:
            self._loop.call_soon_threadsafe(self._drain_outbound)
        except Exception:
            pass

    def _enqueue_frame(self, chunk_8k: bytes, cid: str) -> None:
        if not self._outbound_q or cid != self.active_call_id:
            return
        if self._outbound_q.full():
            try:
                self._outbound_q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        try:
            self._outbound_q.put_nowait(chunk_8k)
        except asyncio.QueueFull:
            pass

    def _drain_outbound(self) -> None:
        if not self._outbound_q:
            return
        while not self._outbound_q.empty():
            try:
                self._outbound_q.get_nowait()
            except asyncio.QueueEmpty:
                break

    def _run_loop(self) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._serve())
        except Exception as exc:
            log.warning("AudioSocket loop exited: %s", exc)
        finally:
            self._running = False
            loop.close()

    async def _serve(self) -> None:
        self._outbound_q = asyncio.Queue(maxsize=250)
        try:
            self._server = await asyncio.start_server(
                self._handle_client, self.host, self.port
            )
            log.info("Asterisk AudioSocket listening on %s:%s", self.host, self.port)
            async with self._server:
                try:
                    await self._server.serve_forever()
                except asyncio.CancelledError:
                    pass
        except OSError as exc:
            log.warning("AudioSocket bind failed on %s:%s: %s", self.host, self.port, exc)

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        from core.call_manager import CALL_MANAGER

        peer = writer.get_extra_info("peername")
        peer_ip = str(peer[0]) if isinstance(peer, tuple) and peer else ""
        try:
            import ipaddress
            ip_obj = ipaddress.ip_address(peer_ip)
            if not (ip_obj.is_loopback or ip_obj.is_private):
                log.warning("Rejected non-private AudioSocket peer: %s", peer_ip)
                writer.close()
                return
        except Exception:
            writer.close()
            return
        # Wait for the PBX handshake before changing the call state.
        try:
            first = await asyncio.wait_for(read_audiosocket_frame(reader), 3)
        except (asyncio.TimeoutError, OSError, EOFError):
            first = None
        if not first or first[0] != KIND_UUID or len(first[1]) != 16 or self._active_writer:
            writer.close()
            return
        cid = CALL_MANAGER.connect_sip()
        if not cid:
            writer.close()
            return
        self.active_call_id = cid
        self._active_uuid = str(uuid.UUID(bytes=first[1]))
        self._active_writer = writer
        self._drain_outbound()
        self._dtmf_buffer.clear()

        async def _sender() -> None:
            assert self._outbound_q is not None
            try:
                while self._active_writer is writer:
                    if not CALL_MANAGER.owns_call(cid):
                        writer.close()
                        return
                    try:
                        chunk_8k = await asyncio.wait_for(self._outbound_q.get(), 1)
                    except asyncio.TimeoutError:
                        continue
                    if not CALL_MANAGER.owns_call(cid):
                        return
                    if CALL_MANAGER.can_send_outbound_audio():
                        writer.write(pack_audiosocket_frame(KIND_AUDIO_8K, chunk_8k))
                        await writer.drain()
            except Exception:
                pass

        send_task = asyncio.create_task(_sender())
        try:
            while True:
                frame = await read_audiosocket_frame(reader)
                if frame is None or not CALL_MANAGER.owns_call(cid):
                    break
                kind, payload = frame
                if kind == KIND_HANGUP:
                    break
                elif kind == KIND_UUID and len(payload) == 16:
                    self._active_uuid = str(uuid.UUID(bytes=payload))
                elif kind == KIND_DTMF and payload:
                    digit = payload[:1].decode("ascii", errors="ignore")
                    self._dtmf_buffer.append(digit)
                    if digit == "*":
                        self.clear_outbound()
                    if self._dtmf_cb:
                        self._dtmf_cb(digit)
                elif kind in (KIND_AUDIO_8K, KIND_AUDIO_16K) and payload:
                    if CALL_MANAGER.can_accept_audio() and self._inbound_cb:
                        pcm16k = (
                            resample_pcm16(payload, 8000, 16000)
                            if kind == KIND_AUDIO_8K
                            else payload
                        )
                        if CALL_MANAGER.check_audio_frame(pcm16k):
                            self._inbound_cb(pcm16k)
                elif kind == KIND_ERROR:
                    log.warning("AudioSocket error frame received")
                    break
        finally:
            send_task.cancel()
            if self._active_writer is writer:
                self._active_writer = None
                self._active_uuid = ""
                self.active_call_id = None
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
            CALL_MANAGER.hang_up("Linphone SIP call ended", call_id=cid)


AUDIOSOCKET_SERVER = AudioSocketServer()


class AsteriskARIClient:
    """Lightweight Asterisk REST Interface (ARI) client using stdlib urllib."""

    def __init__(self) -> None:
        self.active_channel_id: str = ""

    def _cfg(self) -> tuple[str, str, str, str]:
        cfg = load_api_keys()
        ari_url = str(cfg.get("asterisk_ari_url") or "http://127.0.0.1:8088/ari").strip().rstrip("/")
        user = str(cfg.get("asterisk_user") or "ayat_ari").strip()
        pw = str(cfg.get("asterisk_password") or "").strip()
        ext = str(cfg.get("asterisk_mobile_ext") or "1002").strip()
        return ari_url, user, pw, ext

    def _request(self, method: str, path: str, query: dict[str, str] | None = None, timeout: float = 4.0) -> tuple[bool, Any]:
        ari_url, user, pw, _ = self._cfg()
        if not pw:
            return False, "asterisk_password not configured"
        url = f"{ari_url}/{path.lstrip('/')}"
        if query:
            url += "?" + urllib.parse.urlencode(query)
        auth = base64.b64encode(f"{user}:{pw}".encode("utf-8")).decode("ascii")
        req = urllib.request.Request(
            url,
            method=method,
            headers={"Authorization": f"Basic {auth}", "Accept": "application/json"},
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            with opener.open(req, timeout=timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
                return True, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as exc:
            return False, f"HTTP {exc.code}: {exc.reason}"
        except Exception as exc:
            return False, str(exc)

    def get_status(self) -> dict[str, Any]:
        cfg = load_api_keys()
        enabled = bool(cfg.get("asterisk_enabled", False))
        ok_info, info = self._request("GET", "/asterisk/info", timeout=2.5)
        pjsip_1002 = "unknown"
        if ok_info:
            ok_ep, ep = self._request("GET", "/endpoints/PJSIP/1002", timeout=2.5)
            if ok_ep and isinstance(ep, dict):
                pjsip_1002 = str(ep.get("state") or "offline")
        return {
            "enabled": enabled,
            "ari_reachable": ok_info,
            "asterisk_version": (info.get("system", {}).get("version") if isinstance(info, dict) else None),
            "ari_error": None if ok_info else str(info),
            "linphone_1002_state": pjsip_1002,
            "audiosocket_listening": AUDIOSOCKET_SERVER.is_running,
            "audiosocket_port": AUDIOSOCKET_SERVER.port,
            "active_sip_call": AUDIOSOCKET_SERVER.has_active_call,
            "config_generated": (ASTERISK_DIR / "pjsip.conf").exists(),
        }

    def originate_to_mobile(self, reason: str = "AYAT Call", call_id: str = "") -> dict[str, Any]:
        """Originate an outbound call from AYAT to Tarik's Linphone (PJSIP/1002)."""
        _, _, _, ext = self._cfg()
        ok, res = self._request(
            "POST",
            "/channels",
            query={
                "endpoint": f"PJSIP/{ext}",
                "extension": "1001",
                "context": "ayat-outbound",
                "priority": "1",
                "callerId": '"AYAT" <1001>',
                "timeout": "30",
                "label": call_id or reason[:40],
            },
            timeout=5.0,
        )
        if ok and isinstance(res, dict):
            self.active_channel_id = str(res.get("id") or "")
            return {"ok": True, "channel_id": self.active_channel_id, "endpoint": f"PJSIP/{ext}"}
        return {"ok": False, "error": str(res)}

    def hangup_active(self) -> dict[str, Any]:
        return self.hangup_channel(self.active_channel_id)

    def hangup_channel(self, channel_id: str) -> dict[str, Any]:
        if not channel_id:
            return {"ok": False, "error": "No active ARI channel"}
        ok, res = self._request("DELETE", f"/channels/{urllib.parse.quote(channel_id, safe='')}")
        if ok and self.active_channel_id == channel_id:
            self.active_channel_id = ""
        return {"ok": ok, "detail": res}


ARI_CLIENT = AsteriskARIClient()


def _lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def setup_asterisk_config(enable: bool = True) -> dict[str, Any]:
    """Generate secure Asterisk PBX configs (pjsip, extensions, ari, http, docker)
    and store generated SIP/ARI secrets in gitignored config/api_keys.json."""
    cfg = load_api_keys()
    updates: dict[str, Any] = {}
    if enable:
        updates["asterisk_enabled"] = True
    if not cfg.get("asterisk_ari_url"):
        updates["asterisk_ari_url"] = "http://127.0.0.1:8088/ari"
    if not cfg.get("asterisk_user"):
        updates["asterisk_user"] = "ayat_ari"
    if not cfg.get("asterisk_password"):
        updates["asterisk_password"] = secrets.token_urlsafe(18)
    if not cfg.get("sip_ayat_secret"):
        updates["sip_ayat_secret"] = secrets.token_urlsafe(16)
    if not cfg.get("sip_mobile_secret"):
        updates["sip_mobile_secret"] = secrets.token_urlsafe(16)
    if not cfg.get("asterisk_mobile_ext"):
        updates["asterisk_mobile_ext"] = "1002"
    if not cfg.get("ntfy_topic"):
        updates["ntfy_topic"] = f"ayat-tarik-{secrets.token_hex(6)}"
    if updates:
        from memory.config_manager import update_config_values
        update_config_values(updates)
        cfg = load_api_keys()

    ari_user = str(cfg.get("asterisk_user"))
    ari_pass = str(cfg.get("asterisk_password"))
    ext_ayat_pass = str(cfg.get("sip_ayat_secret"))
    ext_mob_pass = str(cfg.get("sip_mobile_secret"))

    ASTERISK_DIR.mkdir(parents=True, exist_ok=True)
    cert_crt = BASE_DIR / "config" / "certs" / "jarvis.crt"
    cert_key = BASE_DIR / "config" / "certs" / "jarvis.key"
    tls_block = ""
    if cert_crt.exists() and cert_key.exists():
        tls_block = """
[transport-tls]
type=transport
protocol=tls
bind=0.0.0.0:5061
cert_file=/etc/asterisk/certs/jarvis.crt
priv_key_file=/etc/asterisk/certs/jarvis.key
method=tlsv1_2
"""

    (ASTERISK_DIR / "pjsip.conf").write_text(
        f"""; Generated by AYAT — gitignored (contains local SIP credentials)
[transport-udp]
type=transport
protocol=udp
bind=0.0.0.0:5060

[transport-tcp]
type=transport
protocol=tcp
bind=0.0.0.0:5060
{tls_block}
; Extension 1001 — AYAT AI Assistant
[1001]
type=endpoint
context=ayat-internal
disallow=all
allow=ulaw,alaw,opus
auth=1001-auth
aors=1001
direct_media=no
rtp_symmetric=yes
force_rport=yes
rewrite_contact=yes

[1001-auth]
type=auth
auth_type=userpass
username=1001
password={ext_ayat_pass}

[1001]
type=aor
max_contacts=2

; Extension 1002 — Tarik's Linphone (Android & iOS)
[1002]
type=endpoint
context=ayat-internal
disallow=all
allow=ulaw,alaw,opus
auth=1002-auth
aors=1002
callerid="Tarik" <1002>
direct_media=no
rtp_symmetric=yes
force_rport=yes
rewrite_contact=yes
media_encryption=sdes

[1002-auth]
type=auth
auth_type=userpass
username=1002
password={ext_mob_pass}

[1002]
type=aor
max_contacts=5
qualify_frequency=30
remove_existing=yes
""",
        encoding="utf-8",
        newline="\n",
    )

    (ASTERISK_DIR / "extensions.conf").write_text(
        """[general]
static=yes
writeprotect=no

[ayat-internal]
; Tarik calls AYAT (1001)
exten => 1001,1,NoOp(Incoming call to AYAT AudioSocket from ${CALLERID(all)})
 same => n,Answer()
 same => n,Set(UUID=${SHELL(cat /proc/sys/kernel/random/uuid):0:36})
 same => n,AudioSocket(${UUID},127.0.0.1:9092)
 same => n,Hangup()

; Internal ring to Tarik's Linphone (1002)
exten => 1002,1,NoOp(Calling Tarik Linphone 1002)
 same => n,Dial(PJSIP/1002,30)
 same => n,Hangup()

[ayat-outbound]
; ARI bridges answered PJSIP/1002 here into AYAT AudioSocket
exten => 1001,1,NoOp(AYAT outbound call answered by Tarik)
 same => n,Answer()
 same => n,Set(UUID=${SHELL(cat /proc/sys/kernel/random/uuid):0:36})
 same => n,AudioSocket(${UUID},127.0.0.1:9092)
 same => n,Hangup()
""",
        encoding="utf-8",
        newline="\n",
    )

    (ASTERISK_DIR / "http.conf").write_text(
        """[general]
enabled=yes
bindaddr=0.0.0.0
bindport=8088
""",
        encoding="utf-8",
        newline="\n",
    )

    (ASTERISK_DIR / "ari.conf").write_text(
        f"""[general]
enabled=yes
pretty=yes

[{ari_user}]
type=user
read_only=no
password={ari_pass}
""",
        encoding="utf-8",
        newline="\n",
    )

    (ASTERISK_DIR / "rtp.conf").write_text(
        """[general]
rtpstart=10000
rtpend=10100
""",
        encoding="utf-8",
        newline="\n",
    )

    (ASTERISK_DIR / "install_asterisk_wsl.sh").write_text(
        """#!/usr/bin/env bash
set -euo pipefail
if ! command -v asterisk >/dev/null 2>&1; then
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y asterisk
fi
CFG_DIR="$(cd "$(dirname "$0")" && pwd)"
WIN_HOST="$(ip route | awk '/default/ {print $3; exit}')"
WIN_HOST="${WIN_HOST:-127.0.0.1}"
cp "$CFG_DIR/pjsip.conf" /etc/asterisk/pjsip.conf
sed "s/127\\.0\\.0\\.1:9092/${WIN_HOST}:9092/g" "$CFG_DIR/extensions.conf" > /etc/asterisk/extensions.conf
cp "$CFG_DIR/http.conf" /etc/asterisk/http.conf
cp "$CFG_DIR/ari.conf" /etc/asterisk/ari.conf
cp "$CFG_DIR/rtp.conf" /etc/asterisk/rtp.conf
if [ -d "$CFG_DIR/../certs" ]; then
  mkdir -p /etc/asterisk/certs
  cp "$CFG_DIR/../certs/jarvis.crt" /etc/asterisk/certs/ || true
  cp "$CFG_DIR/../certs/jarvis.key" /etc/asterisk/certs/ || true
fi
chown -R asterisk:asterisk /etc/asterisk
service asterisk restart || /usr/sbin/asterisk -f &
sleep 1
asterisk -rx "pjsip show endpoints" || true
echo "Asterisk configured and started for AYAT (AudioSocket -> ${WIN_HOST}:9092)!"
""",
        encoding="utf-8",
        newline="\n",
    )

    return {
        "ok": True,
        "asterisk_dir": str(ASTERISK_DIR),
        "linphone_provisioning": {
            "username": "1002",
            "domain_wifi": _lan_ip(),
            "domain_tailscale": "100.95.111.54",
            "port_tcp": 5060,
            "port_tls": 5061,
            "transport": "TCP (or TLS)",
            "ayat_extension": "1001",
            "ntfy_topic": str(cfg.get("ntfy_topic")),
            "ntfy_subscribe_url": f"https://ntfy.sh/{cfg.get('ntfy_topic')}",
        },
    }


def ensure_asterisk_running_wsl() -> dict[str, Any]:
    """Auto-start Asterisk inside WSL2 Ubuntu if configured and not yet reachable."""
    cfg = load_api_keys()
    if not cfg.get("asterisk_enabled"):
        return {"ok": False, "skipped": True, "reason": "asterisk_enabled is false"}
    st = ARI_CLIENT.get_status()
    if st.get("ari_reachable"):
        return {"ok": True, "already_running": True, "status": st}
    import subprocess
    try:
        r = subprocess.run(
            ["wsl", "-d", "Ubuntu", "-u", "root", "--", "service", "asterisk", "start"],
            capture_output=True, text=True, timeout=15,
        )
        return {"ok": r.returncode == 0, "stdout": r.stdout.strip(), "stderr": r.stderr.strip()}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
