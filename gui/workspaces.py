"""Native dashboard workspace routing and honest presentation-only status."""
from __future__ import annotations

# Each existing Hub section belongs to exactly one workspace. No extra runtime.
WORKSPACES = (
    ("Companion", (0, 1, 5, 6, 8)),
    ("Mission", (2, 3)),
    ("Knowledge", (4, 7)),
    ("Connections", (9, 10, 11, 12, 13)),
    ("Security", (15, 17)),
    ("System", (14, 16)),
)


def section_matches(index: int, title: str, query: str, workspace: str | None) -> bool:
    allowed = next((ids for name, ids in WORKSPACES if name == workspace), None)
    return (allowed is None or index in allowed) and query.strip().casefold() in title.casefold()


def microphone_status(state: str, muted: bool, permissions: dict) -> tuple[str, str]:
    """Do not equate a permission or an unmute choice with actual audio capture."""
    if permissions.get("emergency_stop_active") is True:
        return "STOPPED", "MUTED_C"
    if permissions.get("mic_enabled") is not True:
        return "MIC BLOCKED", "MUTED_C"
    if muted:
        return "MIC MUTED", "MUTED_C"
    if state == "LISTENING":
        return "MIC LISTENING", "GREEN"
    if state == "SLEEPING":
        return "MIC STANDBY", "PRI"
    return "MIC ALLOWED", "PRI"


def display_state(runtime: str, mic: str) -> str:
    """Present the runtime state consistently on both header and core."""
    if mic == "STOPPED":
        return "STOPPED"
    if runtime == "LISTENING" and mic in ("MIC BLOCKED", "MIC MUTED"):
        return "MUTED" if mic == "MIC MUTED" else "MIC BLOCKED"
    return runtime


def side_columns(width: int, height: int, focus: bool) -> tuple[int, int, bool]:
    """Keep the central HUD legible, including small display / TV mode."""
    compact = width < 1080 or height < 720
    left = max(190, min(250, int(width * .19)))
    right = max(290, min(420, int(width * (.25 if focus else .27))))
    return left, right, compact
