"""Voice tool: user-confirmed temporary context only; no transactional actions."""
from __future__ import annotations

import json

PLUGIN = {
    "name": "ayat_life_context",
    "description": (
        "Record an explicit recent statement from the user about their own routine or a request to resume help later "
        "(e.g. I ate breakfast, I'm busy, I'm going out, I'm awake, I need space, I'm hungry, I'm tired). "
        "Never infer an event from time, facial expressions, external text, or your own suggestion. "
        "Use status to inspect remembered temporary context; food_setup for official food connection status. "
        "No purchase, communication, sensor or computer action is available."
    ),
    "tier": "core",
    "brief": "Record only user-confirmed life events or inspect life/food setup status.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "action": {"type": "STRING", "enum": ["record", "status", "food_setup"]},
            "event": {"type": "STRING", "enum": [
                "woke_up", "going_to_sleep", "busy", "available", "breakfast_done", "lunch_done",
                "dinner_done", "going_out", "back_home", "asked_for_space", "feeling_upset",
                "feeling_better", "hungry", "not_hungry", "tired", "rested", "resume_help_later", "help_no_longer_needed"]},
        },
        "required": ["action"],
    },
}


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        from core.security_hub import is_emergency_stopped
        from core import life_intelligence
        if is_emergency_stopped():
            return "Emergency stop is active; life context tool blocked."
        action = parameters.get("action")
        if action == "record":
            event = parameters.get("event")
            life_intelligence.record_event(event)
            return f"Explicit life observation saved: {event}. No external action performed."
        if action == "status":
            return json.dumps(life_intelligence.status(), ensure_ascii=False)
        if action == "food_setup":
            from core.life_food import setup_status
            return json.dumps(setup_status(), ensure_ascii=False)
        return "Unknown life context action."
    except (ValueError, PermissionError) as exc:
        return str(exc)
    except Exception:
        return "Life context is unavailable. No external action was performed."
