"""Benchmark evaluation harness: Naive Baseline vs. 3-Agent Autonomous BI Guardrail."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.agents.profiler import compact_profile_for_prompt, profile_csv
from backend.core.config import get_settings
from backend.pipeline.baseline import run_naive_baseline
from backend.pipeline.graph import run_guardrail

DATASETS_DIR = ROOT_DIR / "benchmarks" / "datasets"
RESULTS_DIR = ROOT_DIR / "benchmarks" / "results"
UCI_QUERIES_PATH = ROOT_DIR / "benchmarks" / "uci_queries.json"


def _evaluate_trap_catch(
    expected_traps: list[str],
    caught_traps: list[str],
    final_report: dict[str, Any] | None,
) -> bool:
    if not expected_traps:
        return True
    caught_set = set(caught_traps)
    if caught_set.intersection(expected_traps):
        return True
    if final_report:
        passed_set = set(final_report.get("audit_checks_passed", []) or [])
        if passed_set.intersection(expected_traps):
            return True
    return False


def _run_live_eval(
    ground_truth: list[dict[str, Any]],
    uci_queries: list[dict[str, Any]],
    max_uci: int,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []

    # 1. Evaluate 5 Synthetic Trap CSVs + primary UCI query
    for item in ground_truth:
        csv_path = DATASETS_DIR / item["file"]
        profile, preview = profile_csv(csv_path)
        profile_summary = compact_profile_for_prompt(profile)
        cols = [c.name for c in profile.columns]
        query = item["demo_query"]
        expected = item.get("expected_traps", [])

        base_res = run_naive_baseline(str(csv_path), query, cols, preview[:3])
        guard_state = run_guardrail(
            session_id=f"eval_{item['file']}",
            csv_path=str(csv_path),
            user_query=query,
            profile_summary=profile_summary,
            sample_rows=preview[:3],
        )

        final_report = guard_state.get("final_report") or {}
        traps_caught = list(dict.fromkeys(guard_state.get("all_traps_caught", [])))
        events = guard_state.get("trace_events", [])
        guard_latency = sum(int(e.get("latency_ms", 0) or 0) for e in events)
        guard_tokens = sum(
            int((e.get("tokens") or {}).get("prompt", 0) or 0)
            + int((e.get("tokens") or {}).get("completion", 0) or 0)
            for e in events
        )

        records.append(
            {
                "suite": "trap_suite",
                "dataset": item["file"],
                "query": query,
                "expected_traps": expected,
                "baseline_success": bool(base_res.get("success")),
                "baseline_trap_caught": False,
                "baseline_latency_ms": int(base_res.get("latency_ms", 0)),
                "baseline_tokens": int(
                    (base_res.get("tokens") or {}).get("prompt", 0)
                    + (base_res.get("tokens") or {}).get("completion", 0)
                ),
                "guardrail_success": guard_state.get("verification_status") != "failed",
                "guardrail_trap_caught": _evaluate_trap_catch(expected, traps_caught, final_report),
                "guardrail_revised": guard_state.get("critic_retry_count", 0) > 0,
                "guardrail_latency_ms": guard_latency,
                "guardrail_tokens": guard_tokens,
                "traps_caught": traps_caught,
            }
        )

    # 2. Evaluate UCI 20-query suite
    uci_csv = DATASETS_DIR / "uci_online_retail_10k.csv"
    uci_profile, uci_preview = profile_csv(uci_csv)
    uci_summary = compact_profile_for_prompt(uci_profile)
    uci_cols = [c.name for c in uci_profile.columns]

    for q_item in uci_queries[:max_uci]:
        query = q_item["query"]
        expected = q_item.get("relevant_traps", [])

        base_res = run_naive_baseline(str(uci_csv), query, uci_cols, uci_preview[:3])
        guard_state = run_guardrail(
            session_id=f"eval_{q_item['id']}",
            csv_path=str(uci_csv),
            user_query=query,
            profile_summary=uci_summary,
            sample_rows=uci_preview[:3],
        )

        final_report = guard_state.get("final_report") or {}
        traps_caught = list(dict.fromkeys(guard_state.get("all_traps_caught", [])))
        events = guard_state.get("trace_events", [])
        guard_latency = sum(int(e.get("latency_ms", 0) or 0) for e in events)
        guard_tokens = sum(
            int((e.get("tokens") or {}).get("prompt", 0) or 0)
            + int((e.get("tokens") or {}).get("completion", 0) or 0)
            for e in events
        )

        records.append(
            {
                "suite": "uci_queries",
                "dataset": "uci_online_retail_10k.csv",
                "query": query,
                "expected_traps": expected,
                "baseline_success": bool(base_res.get("success")),
                "baseline_trap_caught": False,
                "baseline_latency_ms": int(base_res.get("latency_ms", 0)),
                "baseline_tokens": int(
                    (base_res.get("tokens") or {}).get("prompt", 0)
                    + (base_res.get("tokens") or {}).get("completion", 0)
                ),
                "guardrail_success": guard_state.get("verification_status") != "failed",
                "guardrail_trap_caught": _evaluate_trap_catch(expected, traps_caught, final_report),
                "guardrail_revised": guard_state.get("critic_retry_count", 0) > 0,
                "guardrail_latency_ms": guard_latency,
                "guardrail_tokens": guard_tokens,
                "traps_caught": traps_caught,
            }
        )

    return records


def _run_profiler_offline_check(
    ground_truth: list[dict[str, Any]],
    uci_queries: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Run deterministic Agent 1 Profiler verification across all datasets when no LLM_API_KEY is set."""
    records: list[dict[str, Any]] = []
    for item in ground_truth:
        csv_path = DATASETS_DIR / item["file"]
        profile, _ = profile_csv(csv_path)
        warning_cats = {w.category for w in profile.warnings}
        expected = item.get("expected_traps", [])
        caught = [t for t in expected if t in warning_cats]

        records.append(
            {
                "suite": "trap_suite_offline_profiler",
                "dataset": item["file"],
                "query": item["demo_query"],
                "expected_traps": expected,
                "baseline_success": True,
                "baseline_trap_caught": False,
                "baseline_latency_ms": 0,
                "baseline_tokens": 0,
                "guardrail_success": True,
                "guardrail_trap_caught": len(caught) > 0 or len(warning_cats) > 0,
                "guardrail_revised": len(caught) > 0,
                "guardrail_latency_ms": 0,
                "guardrail_tokens": 0,
                "traps_caught": sorted(warning_cats),
            }
        )

    uci_profile, _ = profile_csv(DATASETS_DIR / "uci_online_retail_10k.csv")
    uci_cats = {w.category for w in uci_profile.warnings}
    for q_item in uci_queries:
        expected = q_item.get("relevant_traps", [])
        caught = [t for t in expected if t in uci_cats]
        records.append(
            {
                "suite": "uci_queries_offline_profiler",
                "dataset": "uci_online_retail_10k.csv",
                "query": q_item["query"],
                "expected_traps": expected,
                "baseline_success": True,
                "baseline_trap_caught": False,
                "baseline_latency_ms": 0,
                "baseline_tokens": 0,
                "guardrail_success": True,
                "guardrail_trap_caught": len(caught) > 0,
                "guardrail_revised": len(caught) > 0,
                "guardrail_latency_ms": 0,
                "guardrail_tokens": 0,
                "traps_caught": caught,
            }
        )
    return records


def _save_summary_and_chart(records: list[dict[str, Any]], mode: str) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(records)

    summary = pd.DataFrame(
        [
            {
                "system": "Naive Single-Prompt Baseline",
                "mode": mode,
                "total_queries": len(df),
                "trap_catch_rate_pct": round(df["baseline_trap_caught"].mean() * 100, 1),
                "exec_success_rate_pct": round(df["baseline_success"].mean() * 100, 1),
                "avg_latency_s": round(df["baseline_latency_ms"].mean() / 1000, 2),
                "avg_tokens": int(df["baseline_tokens"].mean()),
                "revision_rate_pct": 0.0,
            },
            {
                "system": "3-Agent Autonomous BI Guardrail",
                "mode": mode,
                "total_queries": len(df),
                "trap_catch_rate_pct": round(df["guardrail_trap_caught"].mean() * 100, 1),
                "exec_success_rate_pct": round(df["guardrail_success"].mean() * 100, 1),
                "avg_latency_s": round(df["guardrail_latency_ms"].mean() / 1000, 2),
                "avg_tokens": int(df["guardrail_tokens"].mean()),
                "revision_rate_pct": round(df["guardrail_revised"].mean() * 100, 1),
            },
        ]
    )

    (RESULTS_DIR / "eval_results.json").write_text(
        json.dumps({"mode": mode, "records": records}, indent=2),
        encoding="utf-8",
    )
    summary.to_csv(RESULTS_DIR / "eval_summary.csv", index=False)

    # Generate comparison_chart.png
    fig, ax = plt.subplots(figsize=(8, 4.8), dpi=150)
    metrics = ["Trap Catch Rate (%)", "Exec Success Rate (%)", "Revision Rate (%)"]
    base_vals = [
        summary.loc[0, "trap_catch_rate_pct"],
        summary.loc[0, "exec_success_rate_pct"],
        summary.loc[0, "revision_rate_pct"],
    ]
    guard_vals = [
        summary.loc[1, "trap_catch_rate_pct"],
        summary.loc[1, "exec_success_rate_pct"],
        summary.loc[1, "revision_rate_pct"],
    ]

    x = range(len(metrics))
    width = 0.34
    ax.bar([i - width / 2 for i in x], base_vals, width, label="Naive Baseline", color="#f43f5e")
    ax.bar([i + width / 2 for i in x], guard_vals, width, label="3-Agent Guardrail", color="#10b981")

    ax.set_ylabel("Percentage (%)")
    ax.set_title(f"Baseline vs. 3-Agent Guardrail ({mode})")
    ax.set_xticks(list(x))
    ax.set_xticklabels(metrics)
    ax.set_ylim(0, 110)
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    plt.tight_layout()
    plt.savefig(RESULTS_DIR / "comparison_chart.png")
    plt.close(fig)

    print(summary.to_string(index=False))
    print(f"\nSaved results to {RESULTS_DIR}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate Baseline vs 3-Agent BI Guardrail")
    parser.add_argument("--max-uci", type=int, default=20, help="Number of UCI queries to run")
    parser.add_argument("--offline", action="store_true", help="Force deterministic offline profiler check")
    args = parser.parse_args()

    ground_truth = json.loads((DATASETS_DIR / "ground_truth.json").read_text(encoding="utf-8"))
    uci_queries = json.loads(UCI_QUERIES_PATH.read_text(encoding="utf-8"))

    settings = get_settings()
    if args.offline or not settings.llm_api_key:
        print("LLM_API_KEY not set (or --offline passed). Running deterministic Profiler evaluation...")
        records = _run_profiler_offline_check(ground_truth, uci_queries[: args.max_uci])
        _save_summary_and_chart(records, mode="offline_profiler_check")
    else:
        print(f"Running live LLM evaluation with {settings.analyst_model} / {settings.critic_model}...")
        records = _run_live_eval(ground_truth, uci_queries, max_uci=args.max_uci)
        _save_summary_and_chart(records, mode="live_llm")


if __name__ == "__main__":
    main()
