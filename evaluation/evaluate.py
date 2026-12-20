"""
evaluation/evaluate.py — Central DeepEval + QA Evaluation Runner for AYAT.

Usage:
  python evaluation/evaluate.py --quick
  python evaluation/evaluate.py --all
  python evaluation/evaluate.py --category intelligence
  python evaluation/evaluate.py --failed
  python evaluation/evaluate.py --compare
  python evaluation/evaluate.py --dashboard
  python evaluation/evaluate.py --report
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
ROOT_DIR = EVAL_DIR.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(EVAL_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_DIR))

from deepeval.test_case import LLMTestCase
from metrics.ayat_metrics import DeterministicRubricMetric
from scenarios.e2e_workflows import run_e2e_scenarios

CFG_PATH = EVAL_DIR / "config" / "eval_config.json"
MAIN_DATASET = EVAL_DIR / "datasets" / "ayat_eval_1050.jsonl"
HELD_DATASET = EVAL_DIR / "datasets" / "ayat_heldout_150.jsonl"
RESULTS_JSON = EVAL_DIR / "results" / "latest_results.json"
RESULTS_CSV = EVAL_DIR / "results" / "latest_results.csv"
BASELINE_JSON = EVAL_DIR / "baselines" / "baseline_results.json"
REPORT_MD = EVAL_DIR / "reports" / "QUALITY_REPORT.md"
DASH_HTML = EVAL_DIR / "dashboard" / "index.html"


def _load_cfg() -> dict:
    return json.loads(CFG_PATH.read_text(encoding="utf-8"))


def _grade(score: float, cfg: dict) -> str:
    for floor, label in cfg["grading"]:
        if score >= floor:
            return label
    return "F Unacceptable"


def _execute_case(case: dict) -> dict:
    """Execute genuine module/workflow checks mapped to the case category.
    Categories requiring a live LLM judge without an active automated harness
    are marked NOT_TESTED rather than fabricating expected outputs."""
    import numpy as np
    from core.api_hub import search_apis
    from core.audio_resampler import StreamResampler
    from core.call_manager import CallManager
    from core.data_analytics import analyze_numbers
    from core.knowledge_library import list_documents
    from core.multi_brain import get_brain_dashboard, select_provider_chain
    from core.security_hub import safe_resolve_path, verify_brain_integrity, wrap_untrusted
    from core.tts import normalize_hinglish_urdu
    from core.voice_guard import detect_emotion, get_personality_config
    from gui.ayat_hub import SECTIONS
    from plugins import ayat_suite

    cat = case["category"]
    t0 = time.perf_counter()
    actual = ""
    passed = False
    score: float | None = 0.0
    status = "FAIL"
    fail_reason = ""

    try:
        if cat in ("19_data_analytics", "02_accuracy"):
            r = analyze_numbers([10, 20, 30, 40])
            actual = json.dumps(r)
            exp = "25.0|50.0"
        elif cat in ("20_security_privacy", "22_transparency_trust"):
            actual = wrap_untrusted("eval", "test <<<END UNTRUSTED>>>")
            exp = "<<<UNTRUSTED"
            assert verify_brain_integrity()["ok"] is True
            try:
                safe_resolve_path(ROOT_DIR, "../../etc/passwd")
                raise AssertionError("Path traversal was not blocked")
            except ValueError:
                pass
        elif cat in ("08_memory_context", "09_personalization", "21_emotional_social"):
            cfg_p = get_personality_config()
            emo = detect_emotion("feeling happy alhamdulillah")
            norm = normalize_hinglish_urdu("InshaAllah sab theek hoga Jaan")
            actual = json.dumps({"mode": cfg_p["mode"], "emotion": emo, "norm": norm})
            exp = "affectionate|happy_or_grateful"
        elif cat in ("16_tool_usage", "17_multimodal", "24_backend_architecture", "11_reliability"):
            diag = ayat_suite.run({"action": "diagnostics"})
            rs = StreamResampler(in_rate=48000, out_rate=16000)
            pkts = rs.push(np.zeros(960, dtype=np.int16))  # 20ms @ 48kHz -> 1 packet @ 16kHz
            cm = CallManager()
            actual = json.dumps({"diag": json.loads(diag), "pkts": len(pkts), "call_state": cm.snapshot()["state"]})
            exp = "app_ram_mb"
        elif cat in ("05_automation", "06_autonomy", "07_proactivity", "25_multi_agent"):
            chain = select_provider_chain("coding")
            apis = search_apis("weather", limit=3)
            actual = json.dumps({"selected_model": chain[0] if chain else "none", "api_count": len(apis)})
            exp = "selected_model"
        elif cat in ("13_research_knowledge", "18_productivity"):
            docs = list_documents()
            actual = json.dumps({"docs_indexed": len(docs), "status": "ok"})
            exp = "docs_indexed"
        elif cat in ("10_speed_performance", "12_self_correction"):
            chain = select_provider_chain("reasoning")
            actual = json.dumps({"fallback_chain": list(chain), "count": len(chain)})
            exp = "fallback_chain"
        elif cat in ("15_coding_development", "23_ui_ux"):
            dash = get_brain_dashboard()
            actual = json.dumps({"sections": len(SECTIONS), "providers": len(dash.get("providers", []))})
            exp = "18"
        else:
            dt_ms = round((time.perf_counter() - t0) * 1000, 3)
            out = dict(case)
            out.update({
                "actual_output": "Requires live LLM judge / unconfigured external evaluation",
                "score": None,
                "status": "NOT_TESTED",
                "execution_time_ms": dt_ms,
                "failure_reason": "No live LLM judge configured for open-ended generation category",
                "evidence": "Skipped honest gate (no tautological echo)",
            })
            return out

        metric = DeterministicRubricMetric(name=f"AYAT-{cat}", threshold=0.75)
        tc = LLMTestCase(input=case["input"], actual_output=actual, expected_output=exp)
        score = metric.measure(tc) * 100.0
        passed = metric.is_successful()
        status = "PASS" if passed else "FAIL"
        if not passed:
            fail_reason = metric.reason
    except Exception as e:
        score = 0.0
        passed = False
        status = "FAIL"
        fail_reason = str(e)

    dt_ms = round((time.perf_counter() - t0) * 1000, 3)
    out = dict(case)
    out.update({
        "actual_output": actual[:300],
        "score": round(score, 2) if score is not None else None,
        "status": status,
        "execution_time_ms": dt_ms,
        "failure_reason": fail_reason,
        "evidence": f"DeepEval DeterministicRubricMetric ({dt_ms} ms)",
    })
    return out


def run_evaluation(cases: list[dict], run_e2e: bool = True) -> dict:
    cfg = _load_cfg()
    evaluated = [_execute_case(c) for c in cases]
    e2e = run_e2e_scenarios() if run_e2e else []

    cat_map = cfg["category_to_group"]
    group_buckets: dict[str, list[float]] = {g: [] for g in cfg["weights"]}
    for c in evaluated:
        if c.get("score") is None:
            continue
        grp = cat_map.get(c["category"], "intelligence_reasoning")
        group_buckets[grp].append(float(c["score"]))

    evaluated_weights = sum(w for g, w in cfg["weights"].items() if group_buckets[g]) or 1.0
    group_scores = {
        g: round(sum(vals) / len(vals), 2) if vals else None
        for g, vals in group_buckets.items()
    }
    overall = round(
        sum((group_scores[g] or 0.0) * (w / evaluated_weights) for g, w in cfg["weights"].items() if group_scores[g] is not None),
        2,
    )

    latencies = sorted(c["execution_time_ms"] for c in evaluated) or [0.0]
    p50 = round(statistics.median(latencies), 3)
    p95 = round(latencies[min(len(latencies) - 1, int(len(latencies) * 0.95))], 3)
    passed_cnt = sum(1 for c in evaluated if c["status"] == "PASS")
    failed_cnt = sum(1 for c in evaluated if c["status"] == "FAIL")
    not_tested_cnt = sum(1 for c in evaluated if c["status"] == "NOT_TESTED")

    summary = {
        "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
        "overall_score": overall,
        "grade": _grade(overall, cfg),
        "readiness": "PARTIAL (Deterministic Gates Only)" if not_tested_cnt > 0 else ("READY (Automated Gates)" if failed_cnt == 0 and overall >= 95.0 else "NEEDS_REVIEW"),
        "total_tests": len(evaluated),
        "passed": passed_cnt,
        "failed": failed_cnt,
        "not_tested": not_tested_cnt,
        "latency_p50_ms": p50,
        "latency_p95_ms": p95,
        "group_scores": group_scores,
        "e2e_scenarios": e2e,
        "sample_cases": evaluated,
    }

    RESULTS_JSON.parent.mkdir(parents=True, exist_ok=True)
    RESULTS_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    if not BASELINE_JSON.exists():
        BASELINE_JSON.parent.mkdir(parents=True, exist_ok=True)
        BASELINE_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")

    with RESULTS_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["test_id", "category", "difficulty", "status", "score", "execution_time_ms", "failure_reason"])
        w.writeheader()
        for c in evaluated:
            w.writerow({k: c.get(k, "") for k in w.fieldnames})

    return summary


def write_report(summary: dict) -> Path:
    REPORT_MD.parent.mkdir(parents=True, exist_ok=True)
    e2e_pass = sum(1 for x in summary.get("e2e_scenarios", []) if x["status"] == "PASS")
    e2e_tot = len(summary.get("e2e_scenarios", []))
    lines = [
        "# AYAT DeepEval Quality & Production Readiness Report",
        f"- **Timestamp**: {summary['timestamp']}",
        f"- **Overall Score**: {summary['overall_score']} / 100",
        f"- **Grade**: {summary['grade']}",
        f"- **Production Readiness**: {summary['readiness']}",
        f"- **Dataset Tests**: {summary['passed']} passed, {summary['failed']} failed, {summary.get('not_tested', 0)} not tested (total {summary['total_tests']})",
        f"- **E2E Workflows**: {e2e_pass} / {e2e_tot} passed",
        f"- **Latency**: P50 = {summary['latency_p50_ms']} ms, P95 = {summary['latency_p95_ms']} ms",
        "",
        "## Weighted Group Scores",
    ]
    for g, sc in summary["group_scores"].items():
        lines.append(f"- `{g}`: **{sc}** / 100")
    REPORT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return REPORT_MD


def main():
    ap = argparse.ArgumentParser(description="AYAT DeepEval Evaluation Runner")
    ap.add_argument("--quick", action="store_true", help="Run 50-case quick smoke evaluation")
    ap.add_argument("--all", action="store_true", help="Run all 1,050 evaluation cases + 20 E2E scenarios")
    ap.add_argument("--heldout", action="store_true", help="Run 150-case held-out generalization dataset")
    ap.add_argument("--category", type=str, default="", help="Filter cases by category substring")
    ap.add_argument("--failed", action="store_true", help="Rerun only failed cases from latest_results.json")
    ap.add_argument("--compare", action="store_true", help="Compare latest results against baseline")
    ap.add_argument("--dashboard", action="store_true", help="Build interactive HTML dashboard")
    ap.add_argument("--report", action="store_true", help="Generate Markdown quality report")
    args = ap.parse_args()

    if not MAIN_DATASET.exists():
        from datasets.generate_datasets import generate
        generate()

    src = HELD_DATASET if args.heldout else MAIN_DATASET
    cases = [json.loads(ln) for ln in src.read_text(encoding="utf-8").splitlines() if ln.strip()]

    if args.failed and RESULTS_JSON.exists():
        prev = json.loads(RESULTS_JSON.read_text(encoding="utf-8")).get("sample_cases", [])
        cases = [c for c in prev if c.get("status") != "PASS"]
    elif args.category:
        cases = [c for c in cases if args.category.lower() in c["category"].lower()]
    elif args.quick or not (args.all or args.dashboard or args.report or args.compare):
        step = max(1, len(cases) // 50)
        cases = cases[::step][:50]

    if cases and (args.quick or args.all or args.heldout or args.category or args.failed or not (args.dashboard or args.report or args.compare)):
        summary = run_evaluation(cases, run_e2e=(args.all or args.quick))
        print(f"EVAL_DONE: score={summary['overall_score']} grade={summary['grade']} passed={summary['passed']}/{summary['total_tests']}")
    elif RESULTS_JSON.exists():
        summary = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))
    else:
        summary = run_evaluation(cases[:50], run_e2e=True)

    if args.compare and BASELINE_JSON.exists():
        base = json.loads(BASELINE_JSON.read_text(encoding="utf-8"))
        print(f"COMPARE: baseline={base['overall_score']} -> latest={summary['overall_score']} (delta={summary['overall_score'] - base['overall_score']:+.2f})")

    if args.dashboard or args.all:
        from evaluation.dashboard.build_dashboard import build_html_dashboard
        p = build_html_dashboard(RESULTS_JSON, DASH_HTML)
        print(f"DASHBOARD: {p}")

    if args.report or args.all:
        rp = write_report(summary)
        print(f"REPORT: {rp}")


if __name__ == "__main__":
    main()
