"""
evaluation/dashboard/build_dashboard.py — Generates a standalone interactive HTML
evaluation dashboard using Plotly + real evaluation JSON results.
"""
from __future__ import annotations

import json
from pathlib import Path

import plotly.graph_objects as go


def build_html_dashboard(summary_path: Path, out_html: Path) -> Path:
    data = json.loads(summary_path.read_text(encoding="utf-8"))
    groups = data.get("group_scores", {})
    names = list(groups.keys())
    raw_vals = [groups[k] for k in names]
    vals = [v if v is not None else 0.0 for v in raw_vals]
    texts = [f"{v:.1f}" if v is not None else "NOT TESTED" for v in raw_vals]

    fig = go.Figure(
        data=[go.Bar(x=names, y=vals, marker_color="#2de2c6", text=texts, textposition="auto")]
    )
    fig.update_layout(
        title="AYAT Weighted Category Quality Scores (0-100)",
        template="plotly_dark",
        paper_bgcolor="#04111a",
        plot_bgcolor="#061622",
        yaxis=dict(range=[0, 100]),
        height=380,
    )
    chart_html = fig.to_html(full_html=False, include_plotlyjs="cdn")

    cases = data.get("sample_cases", [])[:200]
    rows_html = "\n".join(
        f"<tr><td>{c['test_id']}</td><td>{c['category']}</td><td>{c['difficulty']}</td>"
        f"<td>{c['status']}</td><td>{c.get('score','')}</td><td>{c.get('execution_time_ms',0)} ms</td></tr>"
        for c in cases
    )

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>AYAT Evaluation Dashboard — DeepEval</title>
<style>
  body {{ font-family: Segoe UI, sans-serif; background: #02060c; color: #e6fffb; margin: 24px; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 12px; margin-bottom: 20px; }}
  .card {{ background: #04111a; border: 1px solid #124254; padding: 14px; border-radius: 8px; }}
  .val {{ font-size: 26px; font-weight: 700; color: #2de2c6; }}
  .lbl {{ font-size: 12px; color: #7ad4cc; text-transform: uppercase; }}
  input {{ background: #04111a; color: #fff; border: 1px solid #124254; padding: 8px 12px; width: 320px; margin-bottom: 10px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ border-bottom: 1px solid #124254; padding: 8px; text-align: left; }}
  th {{ color: #2de2c6; }}
</style>
</head>
<body>
  <h1>✦ AYAT DeepEval Quality & Readiness Dashboard</h1>
  <div class="cards">
    <div class="card"><div class="lbl">Overall Score</div><div class="val">{data['overall_score']:.2f} / 100</div></div>
    <div class="card"><div class="lbl">Grade</div><div class="val">{data['grade']}</div></div>
    <div class="card"><div class="lbl">Readiness</div><div class="val">{data['readiness']}</div></div>
    <div class="card"><div class="lbl">Total Tests</div><div class="val">{data['total_tests']}</div></div>
    <div class="card"><div class="lbl">Passed / Failed</div><div class="val">{data['passed']} / {data['failed']}</div></div>
    <div class="card"><div class="lbl">P50 / P95 Latency</div><div class="val">{data['latency_p50_ms']} / {data['latency_p95_ms']} ms</div></div>
  </div>
  {chart_html}
  <h2>Test Cases (Searchable)</h2>
  <input id="q" placeholder="Filter by ID, category, or status..." oninput="flt()">
  <table id="tbl">
    <thead><tr><th>ID</th><th>Category</th><th>Difficulty</th><th>Status</th><th>Score</th><th>Latency</th></tr></thead>
    <tbody>{rows_html}</tbody>
  </table>
  <script>
    function flt() {{
      const v = document.getElementById('q').value.toLowerCase();
      document.querySelectorAll('#tbl tbody tr').forEach(tr => {{
        tr.style.display = tr.textContent.toLowerCase().includes(v) ? '' : 'none';
      }});
    }}
  </script>
</body>
</html>"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html, encoding="utf-8")
    return out_html
