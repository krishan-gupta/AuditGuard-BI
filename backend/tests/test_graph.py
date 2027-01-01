"""Mocked end-to-end tests for LangGraph retry loops (execution repair + Critic reject->approve)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from backend.agents.profiler import compact_profile_for_prompt, profile_csv
from backend.core.llm_client import LLMCallResult
from backend.core.schemas import (
    AnalystCodeResponse,
    AnalystInsightResponse,
    CriticVerdictResponse,
)
from backend.pipeline.graph import run_guardrail


@pytest.fixture
def tiny_csv(tmp_path: Path) -> Path:
    df = pd.DataFrame(
        {
            "region": ["Region A"] * 40 + ["Region B"] * 40,
            "order_value": [110.0] * 40 + [68.0] * 38 + [45000.0, 45000.0],
        }
    )
    path = tmp_path / "tiny.csv"
    df.to_csv(path, index=False)
    return path


def test_graph_repair_and_critic_reject_then_approve(tiny_csv: Path):
    profile, preview = profile_csv(tiny_csv)
    profile_summary = compact_profile_for_prompt(profile)

    code_calls = [
        # 1) Syntax/runtime error (KeyError) -> triggers sandbox self-repair
        LLMCallResult(
            parsed=AnalystCodeResponse(
                plan="Naive mean by region (has typo)",
                assumptions=[],
                python_code='result["metrics"] = {"top": df.groupby("wrong_col")["order_value"].mean().to_dict()}',
            ),
            latency_ms=100,
            tokens={"prompt": 100, "completion": 50},
        ),
        # 2) Repaired code (only computes mean -> Critic will reject for T2_OUTLIER_SKEW)
        LLMCallResult(
            parsed=AnalystCodeResponse(
                plan="Mean order value by region",
                assumptions=["Grouped by region"],
                python_code=(
                    'g = df.groupby("region")["order_value"].mean().reset_index()\n'
                    'result["metrics"] = {"region_a_mean": float(g.loc[g["region"]=="Region A", "order_value"].iloc[0])}\n'
                    'result["table"] = g.to_dict(orient="records")\n'
                    'result["chart"] = {"type": "bar", "title": "Mean AOV", "x_key": "region", "y_keys": ["order_value"], "y_labels": {"order_value": "Mean"}, "data": g.to_dict(orient="records")}'
                ),
            ),
            latency_ms=120,
            tokens={"prompt": 120, "completion": 60},
        ),
        # 3) Revised code after Critic rejection (computes mean + median)
        LLMCallResult(
            parsed=AnalystCodeResponse(
                plan="Compare mean and median order value by region",
                assumptions=["Computed both mean and median"],
                python_code=(
                    'g = df.groupby("region")["order_value"].agg(["mean", "median", "count"]).reset_index()\n'
                    'result["metrics"] = {"region_a_median": 110.0, "region_b_median": 68.0}\n'
                    'result["table"] = g.to_dict(orient="records")\n'
                    'result["chart"] = {"type": "grouped_bar", "title": "Mean vs Median", "x_key": "region", "y_keys": ["mean", "median"], "y_labels": {"mean": "Mean", "median": "Median"}, "data": g.to_dict(orient="records")}'
                ),
            ),
            latency_ms=130,
            tokens={"prompt": 150, "completion": 70},
        ),
    ]

    insight_calls = [
        LLMCallResult(
            parsed=AnalystInsightResponse(
                headline="Region B has higher mean AOV.",
                draft_insight=["Region B mean is higher."],
                recommended_action="Shift budget to Region B.",
                caveats=[],
            ),
            latency_ms=80,
            tokens={"prompt": 80, "completion": 40},
        ),
        LLMCallResult(
            parsed=AnalystInsightResponse(
                headline="Region A has higher median AOV ($110 vs $68); Region B mean is skewed by 2 wholesale orders.",
                draft_insight=["Region A median: $110", "Region B median: $68"],
                recommended_action="Keep D2C budget in Region A.",
                caveats=["2 wholesale outliers in Region B"],
            ),
            latency_ms=90,
            tokens={"prompt": 90, "completion": 50},
        ),
    ]

    critic_calls = [
        LLMCallResult(
            parsed=CriticVerdictResponse(
                verdict="REJECT",
                triggered_traps=["T2_OUTLIER_SKEW"],
                severity="high",
                flaw_explanation="Only mean() was computed despite extreme outliers.",
                required_python_check="Compute both mean and median per region.",
                audit_checks_passed=[],
            ),
            latency_ms=110,
            tokens={"prompt": 110, "completion": 45},
        ),
        LLMCallResult(
            parsed=CriticVerdictResponse(
                verdict="APPROVE",
                triggered_traps=[],
                severity="none",
                flaw_explanation="Both mean and median computed and compared.",
                required_python_check="",
                audit_checks_passed=["T2_OUTLIER_SKEW"],
            ),
            latency_ms=100,
            tokens={"prompt": 110, "completion": 40},
        ),
    ]

    with (
        patch("backend.pipeline.graph.generate_analysis_code", side_effect=code_calls),
        patch("backend.pipeline.graph.synthesize_insight", side_effect=insight_calls),
        patch("backend.pipeline.graph.audit_analysis", side_effect=critic_calls),
    ):
        final_state = run_guardrail(
            session_id="test-sess",
            csv_path=str(tiny_csv),
            user_query="Which region has highest AOV?",
            profile_summary=profile_summary,
            sample_rows=preview[:3],
        )

    assert final_state["verification_status"] == "revised_after_critic"
    assert "T2_OUTLIER_SKEW" in final_state["all_traps_caught"]
    assert final_state["initial_snapshot"]["headline"] == "Region B has higher mean AOV."
    assert "Region A" in final_state["final_report"]["headline"]
    assert final_state["critic_retry_count"] == 1
    assert len(final_state["trace_events"]) >= 7


def test_graph_max_exec_retries_terminates(tiny_csv: Path):
    profile, preview = profile_csv(tiny_csv)
    profile_summary = compact_profile_for_prompt(profile)

    bad_code = LLMCallResult(
        parsed=AnalystCodeResponse(
            plan="Always fails",
            assumptions=[],
            python_code="x = 1 / 0",
        ),
        latency_ms=50,
        tokens={"prompt": 50, "completion": 20},
    )

    with patch("backend.pipeline.graph.generate_analysis_code", return_value=bad_code):
        final_state = run_guardrail(
            session_id="test-fail",
            csv_path=str(tiny_csv),
            user_query="Divide by zero",
            profile_summary=profile_summary,
            sample_rows=preview[:3],
        )

    assert final_state["verification_status"] == "failed"
    assert final_state["exec_retry_count"] == 2
    report = final_state["final_report"]
    assert "Traceback (most recent call last):" not in report["headline"]
    assert "ZeroDivisionError" in report["headline"]
    assert any("Failing sandbox line 1: x = 1 / 0" in line for line in report["insight"])
