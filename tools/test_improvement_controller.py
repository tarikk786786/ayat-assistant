"""
tools/test_improvement_controller.py — Tests for .improvement state,
ImprovementController lifecycle, resource guard, and evidence-based scorecard.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_improvement_state_files_present() -> None:
    imp = ROOT / ".improvement"
    expected = (
        "STATE.json",
        "TASK_QUEUE.json",
        "REQUIREMENTS.json",
        "BASELINE.json",
        "BENCHMARK_HISTORY.json",
        "ISSUE_REGISTRY.json",
        "RESEARCH_LOG.md",
        "ITERATION_HISTORY.md",
        "BLOCKERS.md",
        "LAST_STABLE_VERSION.json",
        "NEXT_ACTION.md",
    )
    for name in expected:
        p = imp / name
        assert p.exists(), f"Missing .improvement/{name}"
        if name.endswith(".json"):
            json.loads(p.read_text(encoding="utf-8"))
    print("PASS  All 11 .improvement persistent recovery files valid")


def test_controller_and_scorecard() -> None:
    from core.improvement_controller import IMPROVEMENT_CONTROLLER, compute_scorecard

    sc = compute_scorecard()
    assert 0 <= sc["overall_score"] <= 100
    assert len(sc["categories"]) == 14
    assert "REQ-CALL-03" in sc["blocked_requirements"]

    assert IMPROVEMENT_CONTROLLER.start()["ok"] is True
    assert IMPROVEMENT_CONTROLLER.pause()["paused"] is True
    assert IMPROVEMENT_CONTROLLER.resume()["paused"] is False
    hc = IMPROVEMENT_CONTROLLER.run_health_check_now()
    assert (hc["ok"] is True and hc["brain_ok"] is True) or hc.get("skipped") is True
    assert IMPROVEMENT_CONTROLLER.emergency_stop()["emergency"] is True
    print(f"PASS  ImprovementController & Quality Scorecard (overall={sc['overall_score']})")


if __name__ == "__main__":
    test_improvement_state_files_present()
    test_controller_and_scorecard()
    print("ALL_IMPROVEMENT_CONTROLLER_TESTS_PASSED")
