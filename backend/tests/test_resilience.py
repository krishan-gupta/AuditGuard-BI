"""Regression tests for local-proxy quirks, JSON extraction, and baseline fallback."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from backend.agents.analyst import clean_generated_code
from backend.baseline import run_naive_baseline
from backend.llm_client import LLMCallResult, _strip_json_fences
from backend.sandbox import validate_code_ast
from backend.schemas import AnalystCodeResponse


def test_strip_json_fences_handles_prose_and_colon_prefix():
    raw = ': Here is the result:\n{"headline": "OK", "draft_insight": ["a"], "recommended_action": "b", "caveats": []}\nThanks!'
    parsed = json.loads(_strip_json_fences(raw))
    assert parsed["headline"] == "OK"


def test_clean_generated_code_handles_proxy_escapes_and_safe_imports():
    raw = ':\nimport pandas as pd, numpy as np\\nimport scipy.stats as stats\\nfrom scipy.stats import ttest_ind\\nresult["p"] = float(ttest_ind([1,2],[3,4]).pvalue)'
    cleaned = clean_generated_code(raw)
    valid, err = validate_code_ast(cleaned)
    assert valid, f"Expected valid AST, got {err} for:\n{cleaned}"
    assert "import os" not in cleaned


def test_baseline_falls_back_gracefully_if_synthesis_fails(tmp_path: Path):
    csv_path = tmp_path / "mini.csv"
    pd.DataFrame({"region": ["A", "B"], "sales": [100.0, 200.0]}).to_csv(
        csv_path, index=False
    )

    code_res = LLMCallResult(
        parsed=AnalystCodeResponse(
            plan="Sum sales by region",
            assumptions=[],
            python_code=(
                'g = df.groupby("region")["sales"].sum().reset_index()\n'
                'result["metrics"] = {"total_sales": float(df["sales"].sum())}\n'
                'result["table"] = g.to_dict(orient="records")'
            ),
        ),
        latency_ms=50,
        tokens={"prompt": 50, "completion": 20},
    )

    with patch(
        "backend.baseline.invoke_structured_llm",
        side_effect=[code_res, json.JSONDecodeError("Expecting value", "", 0)],
    ):
        out = run_naive_baseline(
            csv_path=str(csv_path),
            user_query="What are total sales?",
            columns=["region", "sales"],
            sample_rows=[{"region": "A", "sales": 100.0}],
        )

    assert out["success"] is True
    assert out["error"] is None
    assert out["metrics"]["total_sales"] == 300.0
    assert "synthesis failed" not in out["headline"].lower()
    assert len(out["insight"]) >= 1
