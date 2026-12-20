"""
core/telecom_adapters.py — Optional, disabled-by-default capability adapters for
WhatsApp Business Calling API, SIP/VoIP, and Asterisk.
Never introduces mandatory paid services or fake telecom connections.
"""
from __future__ import annotations

from typing import Any

from memory.config_manager import load_api_keys


def get_telecom_adapters() -> list[dict[str, Any]]:
    cfg = load_api_keys()
    return [
        {
            "id": "in_app_ws",
            "label": "AYAT Secure In-App Calling (Primary Free)",
            "enabled": True,
            "cost": "Free (LAN / Local TLS WebSocket)",
            "eligible": True,
            "requirements": "Paired mobile browser on iPhone/Android",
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
            "label": "Asterisk AMI / ARI Adapter",
            "enabled": bool(cfg.get("asterisk_enabled", False)),
            "cost": "Free (self-hosted Asterisk PBX)",
            "eligible": bool(cfg.get("asterisk_ari_url") and cfg.get("asterisk_user")),
            "requirements": "Self-hosted Asterisk server with ARI REST/WebSocket enabled",
        },
    ]
