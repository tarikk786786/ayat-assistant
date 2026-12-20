"""
core/data_analytics.py — Lightweight statistical analysis, anomaly detection,
linear forecasting, and CSV/JSON data cleaning using NumPy & Python stdlib.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np


def analyze_numbers(values: list[float]) -> dict[str, Any]:
    arr = np.asarray([float(x) for x in values], dtype=np.float64)
    if arr.size == 0:
        return {"ok": False, "error": "Empty numeric series"}
    mean = float(np.mean(arr))
    std = float(np.std(arr))
    z_scores = ((arr - mean) / std) if std > 1e-12 else np.zeros_like(arr)
    anomalies = [
        {"index": int(i), "value": float(arr[i]), "z_score": round(float(z_scores[i]), 2)}
        for i in range(arr.size)
        if abs(float(z_scores[i])) >= 2.0
    ]
    # Simple linear trend forecast for next step
    if arr.size >= 2:
        x = np.arange(arr.size, dtype=np.float64)
        slope, intercept = np.polyfit(x, arr, 1)
        next_val = float(slope * arr.size + intercept)
    else:
        slope, next_val = 0.0, float(arr[0])

    return {
        "ok": True,
        "count": int(arr.size),
        "min": float(np.min(arr)),
        "max": float(np.max(arr)),
        "mean": round(mean, 4),
        "median": round(float(np.median(arr)), 4),
        "std": round(std, 4),
        "trend_slope": round(float(slope), 4),
        "next_forecast": round(next_val, 4),
        "anomalies": anomalies,
    }


def analyze_csv_file(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {"ok": False, "error": f"File not found: {path}"}
    with p.open("r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
        cols = reader.fieldnames or []
    if not rows:
        return {"ok": True, "rows": 0, "columns": cols, "numeric_summaries": {}}

    summaries: dict[str, Any] = {}
    for col in cols:
        nums: list[float] = []
        for r in rows:
            val = str(r.get(col) or "").strip()
            try:
                nums.append(float(val))
            except ValueError:
                pass
        if nums:
            summaries[col] = analyze_numbers(nums)
    return {"ok": True, "rows": len(rows), "columns": cols, "numeric_summaries": summaries}


def validate_json_data(raw_text: str) -> dict[str, Any]:
    try:
        parsed = json.loads(raw_text)
        return {"ok": True, "type": type(parsed).__name__, "size": len(parsed) if hasattr(parsed, "__len__") else 1}
    except Exception as e:
        return {"ok": False, "error": str(e)}
