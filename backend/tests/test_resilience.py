"""Regression tests for local-proxy quirks, JSON extraction, and baseline fallback."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from backend.agents.analyst import _clean_action_text, _clean_bullet_item, clean_generated_code
from backend.agents.profiler import profile_csv, profile_dataframe
from backend.core.llm_client import LLMCallResult, _strip_json_fences
from backend.core.schemas import AnalystCodeResponse
from backend.pipeline.baseline import run_naive_baseline
from backend.pipeline.graph import _format_latency
from backend.pipeline.pdf_report import _pdf_safe, generate_audit_pdf
from backend.pipeline.sandbox import execute_in_sandbox, validate_code_ast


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
        "backend.pipeline.baseline.invoke_structured_llm",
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


def test_profiler_distinguishes_zero_vs_negative_quantity():
    df_zero = pd.DataFrame(
        {"quantity": [0, 0, 2, 3, 4], "revenue": [0.0, 0.0, 20.0, 30.0, 40.0]}
    )
    prof_zero = profile_dataframe(df_zero)
    t1_zero = [w for w in prof_zero.warnings if w.category == "T1_CANCELLATION_LEAK"]
    assert len(t1_zero) == 1
    assert t1_zero[0].severity == "warning"
    assert "2 zero-quantity rows" in t1_zero[0].title
    assert "negative-quantity" not in t1_zero[0].title

    df_neg = pd.DataFrame(
        {"quantity": [-1, 0, 2, 3, 4], "revenue": [-10.0, 0.0, 20.0, 30.0, 40.0]}
    )
    prof_neg = profile_dataframe(df_neg)
    t1_neg = [w for w in prof_neg.warnings if w.category == "T1_CANCELLATION_LEAK"]
    assert len(t1_neg) == 1
    assert t1_neg[0].severity == "critical"
    assert "1 negative-quantity return rows" in t1_neg[0].title
    assert "1 zero-quantity rows" in t1_neg[0].title


def test_latency_formatting_consistency():
    assert _format_latency(0) == "0.00s"
    assert _format_latency(420) == "0.42s"
    assert _format_latency(999) == "1.00s"
    assert _format_latency(1000) == "1.00s"
    assert _format_latency(9574) == "9.57s"
    assert _format_latency(16898) == "16.90s"


def test_corrupted_dataset_negative_zero_and_invalid_strings(tmp_path: Path):
    rows = []
    # 40 valid positive rows
    for i in range(40):
        rows.append(
            {
                "order_id": f"ORD-{i:03d}",
                "channel": "Email" if i % 2 == 0 else "Paid Social",
                "quantity": 3 + (i % 4),
                "unit_price": 50.0,
                "revenue": (3 + (i % 4)) * 50.0,
            }
        )
    # 5 negative-quantity return rows & negative revenue
    for i in range(5):
        rows.append(
            {
                "order_id": f"RET-{i:03d}",
                "channel": "Email",
                "quantity": -2 - i,
                "unit_price": 50.0,
                "revenue": -(2 + i) * 50.0,
            }
        )
    # 6 zero-quantity rows
    for i in range(6):
        rows.append(
            {
                "order_id": f"ZERO-{i:03d}",
                "channel": "Paid Social",
                "quantity": 0,
                "unit_price": 50.0,
                "revenue": 0.0,
            }
        )
    # 4 intentionally corrupted rows with invalid strings in numeric columns
    corrupted_qty = ["INVALID_QTY", "bad_qty", "TBD", "corrupted"]
    corrupted_rev = ["bad_rev", "ERR", "100.0", "NaN_str"]
    for i in range(4):
        rows.append(
            {
                "order_id": f"BAD-{i:03d}",
                "channel": "Email",
                "quantity": corrupted_qty[i],
                "unit_price": "bad_price" if i == 0 else 50.0,
                "revenue": corrupted_rev[i],
            }
        )

    csv_path = tmp_path / "corrupted_boundary_test.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    profile, _ = profile_csv(csv_path)
    assert profile.row_count == 55

    qty_col = next(c for c in profile.columns if c.name == "quantity")
    assert qty_col.numeric_stats is not None
    assert qty_col.numeric_stats.negative_count == 5
    assert qty_col.numeric_stats.zero_count == 6
    assert qty_col.numeric_stats.invalid_string_count == 4

    rev_col = next(c for c in profile.columns if c.name == "revenue")
    assert rev_col.numeric_stats is not None
    assert rev_col.numeric_stats.negative_count == 5
    assert rev_col.numeric_stats.zero_count == 6
    assert rev_col.numeric_stats.invalid_string_count == 3

    cats = {w.category for w in profile.warnings}
    assert "T1_CANCELLATION_LEAK" in cats
    assert "DATA_CORRUPTION" in cats

    t1_warn = next(w for w in profile.warnings if w.category == "T1_CANCELLATION_LEAK")
    assert "5 negative-quantity return rows" in t1_warn.title
    assert "6 zero-quantity rows" in t1_warn.title
    assert "4 corrupted non-numeric quantity strings" in t1_warn.title

    # Verify sandboxed Pandas boundary coercion handles the corrupted CSV cleanly
    code = """
qty_raw = df['quantity']
qty = pd.to_numeric(qty_raw, errors='coerce')
rev_raw = df['revenue']
rev = pd.to_numeric(rev_raw, errors='coerce')
result['metrics'] = {
    'negative_count': int((qty < 0).sum()),
    'zero_count': int((qty == 0).sum()),
    'invalid_string_count': int(qty_raw.notna().sum() - qty.notna().sum()),
    'valid_positive_revenue': float(rev[qty > 0].sum()),
}
"""
    sb = execute_in_sandbox(code, str(csv_path), timeout=12)
    assert sb.success, sb.traceback
    assert sb.result["metrics"]["negative_count"] == 5
    assert sb.result["metrics"]["zero_count"] == 6
    assert sb.result["metrics"]["invalid_string_count"] == 4


def test_pdf_unicode_sanitization_and_embedded_chart():
    # Ensure non-breaking hyphens, narrow no-break spaces, and math symbols never become '?'
    raw = "Campaign\u2011A rate is 5.79\u202f% (z\u202f=\u202f8.91, p\u202f=\u202f3.25\u00d710\u207b\u00b9\u00b9)"
    safe = _pdf_safe(raw)
    assert "?" not in safe
    assert "Campaign-A" in safe
    assert "5.79 %" in safe
    assert "z = 8.91" in safe
    assert _clean_bullet_item("- Paid Social: 80 orders") == "Paid Social: 80 orders"
    assert _clean_action_text("Capture IDs. Suggested steps:") == "Capture IDs."

    pdf_bytes = generate_audit_pdf(
        session_id="pdfchart1",
        query="Compare Campaign\u2011A vs Campaign\u2011B conversion rate",
        profile={"row_count": 200, "col_count": 6, "warnings": []},
        report={
            "verification_status": "revised_after_critic",
            "status_label": "Revised after Critic Catch",
            "headline": "Campaign\u2011B outperforms Campaign\u2011A at 5.79\u202f% vs 3.0\u202f%.",
            "insight": ["- Two\u2011proportion z\u2011test (z\u202f=\u202f8.91, p\u202f=\u202f3.25\u00d710\u207b\u00b9\u00b9)."],
            "recommended_action": "Scale Campaign\u2011B. Suggested steps:",
            "metrics": {"campaign_a_rate": 0.03, "campaign_b_rate": 0.0579},
            "table": [
                {"campaign": "Campaign A", "desktop_rate": 7.0, "mobile_rate": 3.0},
                {"campaign": "Campaign B", "desktop_rate": 8.0, "mobile_rate": 4.5},
            ],
            "audit_checks_passed": [
                "T1_CANCELLATION_LEAK",
                "T2_OUTLIER_SKEW",
                "T3_SMALL_SAMPLE",
                "T4_MISSING_ID_BIAS",
                "T5_SIMPSONS_PARADOX",
                "T6_SPURIOUS_CORRELATION",
            ],
            "chart_spec": {
                "type": "grouped_bar",
                "title": "Conversion Rate by Campaign & Device",
                "x_key": "campaign",
                "y_keys": ["desktop_rate", "mobile_rate"],
                "y_labels": {"desktop_rate": "Desktop (%)", "mobile_rate": "Mobile (%)"},
                "data": [
                    {"campaign": "Campaign A", "desktop_rate": 7.0, "mobile_rate": 3.0},
                    {"campaign": "Campaign B", "desktop_rate": 8.0, "mobile_rate": 4.5},
                ],
            },
            "traps_caught": ["T5_SIMPSONS_PARADOX"],
        },
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert b"/Subtype /Image" in pdf_bytes
    assert len(pdf_bytes) > 8000

    # Also verify fallback chart rendering (no chart_spec) and proportional numeric table formatting
    fallback_pdf = generate_audit_pdf(
        session_id="pdffallback",
        query="Check repeat rate by category",
        profile={"row_count": 120, "col_count": 5, "warnings": []},
        report={
            "verification_status": "verified_first_pass",
            "status_label": "Verified (1st Pass)",
            "headline": "Luxury Candles repeat rate requires small-sample caution.",
            "insight": ["- Skincare leads reliable segments."],
            "recommended_action": "Wait for n >= 30.",
            "metrics": {"negative_count": 0, "zero_count": 73, "invalid_string_count": 0},
            "table": [
                {"category": "Luxury Candles", "repeat_rate": 1.0, "n": 3, "lower_bound": 0.4385},
                {"category": "Skincare", "repeat_rate": 0.4235, "n": 85, "lower_bound": 0.324},
            ],
            "audit_checks_passed": ["T1_CANCELLATION_LEAK", "T3_SMALL_SAMPLE"],
            "chart_spec": None,
            "traps_caught": [],
        },
    )
    assert fallback_pdf.startswith(b"%PDF-")
    assert b"/Subtype /Image" in fallback_pdf

    # Out-of-scope queries stay compact without claiming 6-trap statistical verification
    oos_pdf = generate_audit_pdf(
        session_id="oos1",
        query="is momos tasty or burger??",
        profile={
            "row_count": 1000,
            "col_count": 8,
            "warnings": [
                {
                    "severity": "critical",
                    "title": "Cancellation & Return Rows Detected (19494 'C'-prefixed cancellation invoices & 22950 negative-quantity return rows)",
                    "detail": "Separate negative returns.",
                }
            ]
            * 7,
        },
        report={
            "verification_status": "out_of_scope",
            "status_label": "Out of Scope (No Data Match)",
            "headline": "No food-item data available.",
            "insight": ["Dataset contains retail transactions only."],
            "recommended_action": "Upload food-related feedback data.",
            "metrics": {},
            "table": [{"status": "Out of Scope"}],
            "audit_checks_passed": [],
            "traps_caught": [],
        },
    )
    assert oos_pdf.startswith(b"%PDF-")
    assert b"/Count 1" in oos_pdf


def test_analyze_baseline_endpoint_supports_mid_run_comparison(tmp_path: Path):
    from fastapi.testclient import TestClient

    from backend.core.session_store import session_store
    from backend.main import app

    csv_path = tmp_path / "mini.csv"
    pd.DataFrame({"category": ["A", "B"], "revenue": [100.0, 200.0]}).to_csv(csv_path, index=False)
    sess = session_store.create_from_upload("mini.csv", csv_path.read_bytes())

    client = TestClient(app)

    assert client.post(
        "/api/analyze/baseline",
        json={"session_id": "missing_sess", "query": "What is revenue?"},
    ).status_code == 404

    assert client.post(
        "/api/analyze/baseline",
        json={"session_id": sess.session_id, "query": "   "},
    ).status_code == 400

    mock_baseline = {
        "success": True,
        "headline": "Total revenue is $300.",
        "insight": ["Category B generated $200 vs $100 for Category A."],
        "recommended_action": "Focus on Category B.",
        "code": "result['metrics'] = {'total': 300}",
        "metrics": {"total": 300},
        "table": [],
        "chart_spec": None,
        "latency_ms": 120,
        "latency_s": 0.12,
        "tokens": {"prompt": 50, "completion": 25},
        "error": None,
    }
    with patch("backend.main.run_naive_baseline", return_value=mock_baseline) as patched:
        resp = client.post(
            "/api/analyze/baseline",
            json={"session_id": sess.session_id, "query": "What is revenue by category?"},
        )
    assert resp.status_code == 200
    assert resp.json()["headline"] == "Total revenue is $300."
    assert patched.call_count == 1
