"""
core/telecom_adapters.py — WebRTC ICE/STUN/TURN configuration and optional,
disabled-by-default capability adapters for WhatsApp Business Calling API,
SIP/VoIP, LiveKit SIP, Asterisk, and FreeSWITCH.
Never introduces mandatory paid services or fake telecom connections.
"""
from __future__ import annotations

import importlib.util
from typing import Any

from memory.config_manager import load_api_keys


def get_ice_config() -> dict[str, Any]:
    """Return ICE/STUN/TURN configuration for WebRTC / remote connectivity."""
    cfg = load_api_keys()
    ice_servers: list[dict[str, Any]] = [
        {"urls": ["stun:stun.l.google.com:19302", "stun:stun1.l.google.com:19302"]},
    ]
    turn_url = str(cfg.get("coturn_url") or "").strip()
    if turn_url:
        entry: dict[str, Any] = {"urls": [turn_url]}
        if cfg.get("coturn_username"):
            entry["username"] = str(cfg["coturn_username"])
        if cfg.get("coturn_credential"):
            entry["credential"] = str(cfg["coturn_credential"])
        ice_servers.append(entry)
    return {
        "iceServers": ice_servers,
        "coturn_configured": bool(turn_url),
        "aiortc_installed": importlib.util.find_spec("aiortc") is not None,
        "primary_transport": "audioworklet_tls_websocket",
    }


def get_telecom_adapters() -> list[dict[str, Any]]:
    cfg = load_api_keys()
    return [
        {
            "id": "livekit_webrtc",
            "label": "LiveKit WebRTC Personal Calling (Primary Internet Calling)",
            "enabled": bool(cfg.get("livekit_url") and cfg.get("livekit_api_key") and cfg.get("livekit_api_secret")),
            "cost": "Free (self-hosted LiveKit or free-tier Cloud, zero SIM)",
            "eligible": bool(cfg.get("livekit_url") and cfg.get("livekit_api_key") and cfg.get("livekit_api_secret")),
            "requirements": "livekit_url, livekit_api_key, livekit_api_secret + paired mobile companion",
        },
        {
            "id": "in_app_ws",
            "label": "AYAT Secure In-App Calling (20ms AudioWorklet + TLS WS)",
            "enabled": True,
            "cost": "Free (LAN / Tailscale / TLS WebSocket)",
            "eligible": True,
            "requirements": "Paired mobile browser on iPhone Safari / Android Chrome",
        },
        {
            "id": "webrtc_aiortc",
            "label": "WebRTC Media Transport (aiortc + coturn)",
            "enabled": importlib.util.find_spec("aiortc") is not None,
            "cost": "Free (self-hosted coturn TURN)",
            "eligible": importlib.util.find_spec("aiortc") is not None,
            "requirements": "pip install aiortc + self-hosted coturn TURN server for NAT traversal",
        },
        {
            "id": "livekit_sip",
            "label": "LiveKit SIP Bridge",
            "enabled": bool(cfg.get("livekit_sip_enabled", False)),
            "cost": "Self-hosted LiveKit (Free) or LiveKit Cloud + SIP trunk fees",
            "eligible": bool(cfg.get("livekit_url") and cfg.get("livekit_api_key")),
            "requirements": "LiveKit server, LiveKit SIP service, and configured SIP trunk",
        },
        {
            "id": "whatsapp_calling",
            "label": "Official WhatsApp Business Calling API",
            "enabled": bool(cfg.get("whatsapp_calling_enabled", False)),
            "cost": "Meta Business Cloud API conversation/calling rates may apply",
            "eligible": bool(cfg.get("whatsapp_token") and cfg.get("whatsapp_phone_number_id")),
            "requirements": "Verified Meta Business Account, WhatsApp Cloud API token, Phone Number ID & regional Calling eligibility",
        },
        {
            "id": "sip_voip",
            "label": "SIP / VoIP Trunk Adapter",
            "enabled": bool(cfg.get("sip_enabled", False)),
            "cost": "Depends on user-configured SIP provider",
            "eligible": bool(cfg.get("sip_server") and cfg.get("sip_username")),
            "requirements": "SIP Registrar host, credentials, and local/NAT UDP/TLS port configuration",
        },
        {
            "id": "asterisk",
            "label": "Asterisk PBX + AudioSocket + Linphone (Android/iOS)",
            "enabled": bool(cfg.get("asterisk_enabled", False)),
            "cost": "Free (self-hosted Asterisk + Linphone + ntfy fallback)",
            "eligible": bool(cfg.get("asterisk_ari_url") and cfg.get("asterisk_user")),
            "requirements": "Self-hosted Asterisk PBX (ARI 8088 + PJSIP 5060/5061 + AudioSocket 9092)",
        },
        {
            "id": "freeswitch",
            "label": "FreeSWITCH ESL Adapter",
            "enabled": bool(cfg.get("freeswitch_enabled", False)),
            "cost": "Free (self-hosted FreeSWITCH)",
            "eligible": bool(cfg.get("freeswitch_host") and cfg.get("freeswitch_password")),
            "requirements": "Self-hosted FreeSWITCH Event Socket Library (ESL) + SIP trunk",
        },
    ]
