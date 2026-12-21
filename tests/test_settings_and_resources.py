"""
Tests for centralized atomic settings service (fixes silent discard of kokoro_voice/tts_speed)
and system vs AYAT process-tree resource governor.
"""
from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))


def test_settings_persists_kokoro_voice_tts_speed_and_resource_mode(tmp_path):
    from core import settings_service as ss
    from core import voice_guard as vg

    cfg_file = tmp_path / "ayat_personality.json"
    seen: list[dict] = []
    ss.on_settings_change(seen.append)

    with patch.object(vg, "PERSONALITY_FILE", cfg_file):
        updated = vg.update_personality_config(
            mode="caring",
            language_style="roman_urdu",
            kokoro_voice="hf_beta",
            tts_speed=1.15,
            resource_mode="lightweight",
            daily_briefing_enabled=False,
            proactive_checkins=True,
        )
        assert updated["kokoro_voice"] == "hf_beta"
        assert updated["tts_speed"] == 1.15
        assert updated["resource_mode"] == "lightweight"
        assert updated["daily_briefing_enabled"] is False
        assert updated["proactive_checkins"] is True

        reloaded = vg.get_personality_config()
        assert reloaded["kokoro_voice"] == "hf_beta"
        assert reloaded["tts_speed"] == 1.15
        assert reloaded["resource_mode"] == "lightweight"
        assert reloaded["language_style"] == "roman_urdu"
        assert len(seen) >= 1


def test_settings_rejects_unknown_keys_explicitly(tmp_path):
    from core import settings_service as ss

    cfg_file = tmp_path / "settings.json"
    with pytest.raises(ValueError, match="Unknown setting key"):
        ss.update_settings({"nonexistent_xyz": 123}, path=cfg_file, strict=True)

    res = ss.update_settings({"nonexistent_xyz": 123}, path=cfg_file, strict=False)
    assert res.get("_validation_warnings")


def test_resource_governor_separates_system_and_ayat_usage():
    from core.resource_governor import get_resource_policy, get_resource_snapshot

    snap = get_resource_snapshot()
    assert snap["system_ram_total_gb"] > 0
    assert snap["ayat_ram_mb"] > 0
    assert snap["background_threads"] >= 1

    for mode in ("ultra_low_power", "lightweight", "balanced", "performance", "auto"):
        pol = get_resource_policy(mode)
        assert pol["mode"] in ("ultra_low_power", "lightweight", "balanced", "performance")
        assert "animation_fps" in pol["policy"]
