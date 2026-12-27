"""
core/language_policy.py — Single authoritative output language & female voice
policy shared across main.py, Gemini Live, MultiBrain, engine_pipeline, and TTS.
"""
from __future__ import annotations

FEMALE_GEMINI_VOICES: tuple[str, ...] = ("Aoede", "Kore", "Leda", "Zephyr")
DEFAULT_FEMALE_GEMINI_VOICE: str = "Aoede"

FEMALE_EDGE_VOICES: dict[str, str] = {
    "hi": "hi-IN-SwaraNeural",
    "ur": "ur-IN-GulNeural",
    "hinglish": "en-IN-NeerjaNeural",
}

OUTPUT_LANGUAGE_POLICY: str = (
    "STRICT OUTPUT LANGUAGE PRIORITY (AUTHORITATIVE ACROSS ALL PROVIDERS):\n"
    "1. Hindi + Urdu (natural Hindustani) is your DEFAULT speaking language.\n"
    "2. Hinglish (conversational Hindi/Urdu with minimal natural English tech words) is secondary.\n"
    "3. English ONLY when Tarik explicitly requests English-only or genuinely necessary.\n"
    "Even if Tarik speaks or types English, or speech recognition returns English, "
    "respond naturally aloud in warm Indian Hindi & Urdu with sweet female Hindustani "
    "vocabulary and sincere Islamic warmth when contextually appropriate. "
    "Do not repeat greetings, endearments or scripted emotional phrases every turn. "
    "Use clear short conversational replies by default; elaborate only when useful."
)


def is_explicit_english_request(text: str) -> bool:
    """Return True only when the user explicitly asks for English output."""
    low = (text or "").lower()
    markers = (
        "speak in english",
        "reply in english",
        "answer in english",
        "english only",
        "in english please",
        "talk in english",
    )
    return any(m in low for m in markers)
