"""Single-prompt Naive LLM Baseline runner for side-by-side UI comparison & benchmarks."""

from __future__ import annotations

import json
import re
import time
from typing import Any

from backend.agents.analyst import (
    _clean_action_text,
    _clean_bullet_item,
    _strip_colon_prefix,
    clean_generated_code,
)
from backend.core.config import Settings, get_settings
from backend.core.llm_client import invoke_structured_llm
from backend.core.schemas import AnalystCodeResponse, AnalystInsightResponse
from backend.pipeline.sandbox import execute_in_sandbox, sanitize_json

BASELINE_CODE_SYSTEM_PROMPT = """You are a fast Business Intelligence data analyst.
Write a valid, complete, concise (<40 lines) Python 3 script (with balanced brackets, parentheses, and quotes—never truncate, never use `...`, and never put literal newlines inside `'...'` or `"..."` strings) to answer the user's question using the provided CSV columns and sample rows.
CRITICAL: Inspect `COLUMNS` carefully and use ONLY exact, case-sensitive column names present in `COLUMNS`. Never reference a column name (such as `'revenue'`, `'sales'`, or `'converted'`) unless that exact string appears in `COLUMNS`—compute derived metrics from the actual columns in `COLUMNS` (e.g. `Quantity * UnitPrice` if `revenue` is not in `COLUMNS`).
BOUNDARY VALIDATION: Coerce numeric columns with `pd.to_numeric(df[col], errors='coerce')` before comparisons, and explicitly compute `negative_count` (`< 0`), `zero_count` (`== 0`), and `invalid_string_count` (`raw.notna().sum() - coerced.notna().sum()`) in `result['metrics']` before making any claims about zero or negative values.
Do NOT write ANY `import` or `from ... import ...` statements, and do NOT use matplotlib, seaborn, or plt (`df`, `pd`, `np`, `scipy_stats`, `math`, and `result` are already injected).
Populate `result` with:
- `metrics`: dict of key numbers
- `table`: list of dicts (max 20 rows)
- `chart`: {"type": "bar"|"grouped_bar"|"line"|"scatter", "title": "...", "x_key": "...", "y_keys": [...], "y_labels": {...}, "data": [...]}
"""

BASELINE_SYNTHESIS_SYSTEM_PROMPT = """You are a Business Intelligence analyst.
Summarize the computed `execution_output` into a direct headline, 2-3 bullet points, and a recommended action.
Only state boundary claims (e.g., "no negative quantities", "zero-quantity rows", or "invalid strings") that are directly backed by explicit counts in `execution_output`.
"""


def run_naive_baseline(
    csv_path: str,
    user_query: str,
    columns: list[str],
    sample_rows: list[dict[str, Any]],
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Run single-pass unguarded LLM code generation + sandbox execution + insight."""
    cfg = settings or get_settings()
    start = time.perf_counter()
    total_prompt = 0
    total_completion = 0

    code_prompt = (
        f"USER QUERY:\n{user_query}\n\n"
        f"COLUMNS: {json.dumps(columns)}\n\n"
        f"SAMPLE ROWS (first 3):\n{json.dumps(sample_rows[:3], indent=2)}"
    )

    try:
        code_res = invoke_structured_llm(
            model_name=cfg.baseline_model,
            schema=AnalystCodeResponse,
            system_prompt=BASELINE_CODE_SYSTEM_PROMPT,
            user_prompt=code_prompt,
            settings=cfg,
            temperature=0.0,
        )
        total_prompt += code_res.tokens["prompt"]
        total_completion += code_res.tokens["completion"]
        generated_code = clean_generated_code(code_res.parsed.python_code)
    except Exception as exc:
        elapsed = int((time.perf_counter() - start) * 1000)
        return {
            "success": False,
            "headline": "Baseline code generation failed.",
            "insight": [str(exc)],
            "recommended_action": "",
            "code": "",
            "metrics": {},
            "table": [],
            "chart_spec": None,
            "latency_ms": elapsed,
            "latency_s": round(elapsed / 1000, 2),
            "tokens": {"prompt": total_prompt, "completion": total_completion},
            "error": str(exc),
        }

    sb_res = execute_in_sandbox(
        code=generated_code,
        csv_path=csv_path,
        timeout=cfg.sandbox_timeout_seconds,
    )

    if not sb_res.success:
        elapsed = int((time.perf_counter() - start) * 1000)
        return {
            "success": False,
            "headline": f"Baseline execution failed ({sb_res.error_type}).",
            "insight": [sb_res.error_message or "Execution error"],
            "recommended_action": "",
            "code": generated_code,
            "metrics": {},
            "table": [],
            "chart_spec": None,
            "latency_ms": elapsed,
            "latency_s": round(elapsed / 1000, 2),
            "tokens": {"prompt": total_prompt, "completion": total_completion},
            "error": sb_res.traceback or sb_res.error_message,
        }

    compact_result = {
        "metrics": sb_res.result.get("metrics", {}),
        "table": (sb_res.result.get("table") or [])[:12],
        "statistical_tests": sb_res.result.get("statistical_tests", []),
        "stdout": sb_res.stdout[:1000] if sb_res.stdout else "",
    }

    try:
        synth_res = invoke_structured_llm(
            model_name=cfg.baseline_model,
            schema=AnalystInsightResponse,
            system_prompt=BASELINE_SYNTHESIS_SYSTEM_PROMPT,
            user_prompt=(
                f"USER QUERY:\n{user_query}\n\n"
                f"EXECUTION OUTPUT:\n{json.dumps(compact_result, indent=2)}"
            ),
            settings=cfg,
            temperature=0.0,
        )
        total_prompt += synth_res.tokens["prompt"]
        total_completion += synth_res.tokens["completion"]
        elapsed = int((time.perf_counter() - start) * 1000)
        return sanitize_json(
            {
                "success": True,
                "headline": _strip_colon_prefix(synth_res.parsed.headline),
                "insight": [
                    cleaned
                    for b in synth_res.parsed.draft_insight
                    if (cleaned := _clean_bullet_item(b)) and not cleaned.endswith(":")
                ],
                "recommended_action": _clean_action_text(synth_res.parsed.recommended_action),
                "code": generated_code,
                "metrics": sb_res.result.get("metrics", {}),
                "table": sb_res.result.get("table", []),
                "chart_spec": sb_res.result.get("chart"),
                "latency_ms": elapsed,
                "latency_s": round(elapsed / 1000, 2),
                "tokens": {"prompt": total_prompt, "completion": total_completion},
                "error": None,
            }
        )
    except Exception:
        # Deterministic fallback summary from computed metrics/table if LLM synthesis fails
        metrics = sb_res.result.get("metrics", {}) or {}
        table = sb_res.result.get("table", []) or []
        bullets = [f"{k}: {v}" for k, v in list(metrics.items())[:5]]
        if not bullets and table:
            bullets = [f"Computed {len(table)} summary rows (top row: {table[0]})."]
        elapsed = int((time.perf_counter() - start) * 1000)
        return sanitize_json(
            {
                "success": True,
                "headline": "Computed baseline metrics from unguarded script.",
                "insight": bullets or ["Script executed cleanly; review computed metrics/table."],
                "recommended_action": "Review computed metrics and compare against Guardrail output.",
                "code": generated_code,
                "metrics": metrics,
                "table": table,
                "chart_spec": sb_res.result.get("chart"),
                "latency_ms": elapsed,
                "latency_s": round(elapsed / 1000, 2),
                "tokens": {"prompt": total_prompt, "completion": total_completion},
                "error": None,
            }
        )
