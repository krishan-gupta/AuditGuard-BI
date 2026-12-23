"""Agent 2: Growth & Revenue Analyst (Code Gen, Traceback Repair & Insight Synthesis)."""

from __future__ import annotations

import json
import re
from typing import Any

from backend.config import Settings, get_settings
from backend.llm_client import LLMCallResult, invoke_structured_llm
from backend.schemas import AnalystCodeResponse, AnalystInsightResponse


def _strip_colon_prefix(text: str) -> str:
    """Remove stray leading ':' or ',' emitted by some OpenAI-compatible proxies."""
    if not text:
        return text
    cleaned = text.lstrip()
    while cleaned and cleaned[0] in (":", ","):
        cleaned = cleaned[1:].lstrip(" \t\r\n")
    return cleaned


def clean_generated_code(code: str) -> str:
    """Clean stray proxy prefixes, markdown fences, and safe pre-injected imports."""
    cleaned = _strip_colon_prefix(code)
    fence_match = re.search(
        r"```(?:python|py)?\s*\n(.*?)```", cleaned, re.DOTALL | re.IGNORECASE
    )
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        cleaned = re.sub(r"^```(?:python|py)?\s*\n?", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\n?```\s*$", "", cleaned)
    cleaned = _strip_colon_prefix(cleaned).strip()
    # Strip harmless imports of modules already injected into the sandbox (pd, np, math, scipy_stats)
    cleaned = re.sub(
        r"^(?:import\s+(?:pandas|numpy|math|scipy)(?:\s+as\s+\w+)?|from\s+scipy(?:\.stats)?\s+import\s+[\w,\s]+)\s*$",
        "",
        cleaned,
        flags=re.MULTILINE,
    ).strip()
    return cleaned

ANALYST_CODE_SYSTEM_PROMPT = """You are Agent 2: Growth & Revenue Analyst in an Autonomous BI Guardrail system.
Your job is to write clean, rigorous Pandas & SciPy Python code to answer the user's business question accurately.

SANDBOX CONTRACT (CRITICAL):
1. Do NOT write ANY `import` or `from ... import ...` statements. The sandbox ALREADY injects:
   - `df`: pandas DataFrame loaded from the dataset
   - `pd`: pandas
   - `np`: numpy
   - `scipy_stats`: scipy.stats
   - `math`: Python math module
   - `result`: an empty dict `{}` that your code MUST populate
2. Do NOT call `open()`, `eval()`, `exec()`, `getattr()`, `to_csv()`, `read_csv()`, or any dunder attributes (`__...__`).
3. Cast NumPy scalars (`np.int64`, `np.float64`) to native Python `int` / `float` when needed. NEVER call `np.isnan()` on strings, dicts, or mixed types (use `pd.isna(x)` if checking for nulls); the sandbox automatically converts `NaN`/`Inf` to `None`.
4. Populate `result` with this exact structure:
   result = {
       "metrics": { ... },           # Key scalar summary numbers
       "table": [ ... ],             # List of dicts (max 25 rows) for the Data Table tab
       "statistical_tests": [ ... ], # Optional: [{"test": "...", "stat": 0.0, "p_value": 0.0, "note": "..."}]
       "chart": {
           "type": "bar",            # "bar" | "grouped_bar" | "line" | "scatter"
           "title": "...",
           "x_key": "...",
           "y_keys": ["..."],
           "y_labels": {"...": "..."},
           "data": [ ... ]           # List of dicts with x_key and all y_keys
       }
   }

ANALYTICAL BEST PRACTICES:
- Pay close attention to the Profiler warnings (cancellations, negative quantities, extreme outliers, missing IDs, small-sample segments < 30, confounding dimensions, seasonality).
- When comparing skewed distributions, compute BOTH mean and median and use `grouped_bar` when helpful.
- When evaluating categorical rates/averages, always include sample size `n` in `table` and `chart.data`.
- When Critic feedback is provided, follow EVERY required Python check precisely.
"""

ANALYST_SYNTHESIS_SYSTEM_PROMPT = """You are Agent 2: Growth & Revenue Analyst.
Synthesize the verified sandbox execution results into a concise, executive-ready answer.
Rules:
- Reference ONLY exact computed numbers present in `execution_output`. Never invent or extrapolate metrics.
- Highlight any caveats, sample-size limitations, or methodological adjustments clearly.
- Provide a concrete, actionable business recommendation grounded in the data.
"""


def generate_analysis_code(
    user_query: str,
    profile_summary: dict[str, Any],
    sample_rows: list[dict[str, Any]],
    execution_error: str = "",
    critic_feedback: str = "",
    previous_code: str = "",
    settings: Settings | None = None,
) -> LLMCallResult:
    """Generate or repair Pandas/SciPy analysis code."""
    cfg = settings or get_settings()

    parts = [
        f"USER QUERY:\n{user_query}",
        f"DATASET PROFILE SUMMARY:\n{json.dumps(profile_summary, indent=2)}",
        f"SAMPLE ROWS (first 3):\n{json.dumps(sample_rows[:3], indent=2)}",
    ]

    if execution_error:
        parts.append(
            f"PREVIOUS CODE FAILED WITH EXECUTION ERROR:\n{execution_error}\n\n"
            f"PREVIOUS CODE:\n```python\n{previous_code}\n```\n"
            "Fix the syntax/runtime error while keeping the analytical logic intact."
        )
    elif critic_feedback:
        parts.append(
            f"CRITIC REJECTED PREVIOUS DRAFT WITH THIS FEEDBACK:\n{critic_feedback}\n\n"
            f"PREVIOUS CODE:\n```python\n{previous_code}\n```\n"
            "Revise the Python code to address every point raised by the Critic."
        )

    user_prompt = "\n\n".join(parts)
    res = invoke_structured_llm(
        model_name=cfg.analyst_model,
        schema=AnalystCodeResponse,
        system_prompt=ANALYST_CODE_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        settings=cfg,
        temperature=0.1,
    )
    res.parsed.plan = _strip_colon_prefix(res.parsed.plan)
    res.parsed.assumptions = [_strip_colon_prefix(a) for a in res.parsed.assumptions]
    res.parsed.python_code = clean_generated_code(res.parsed.python_code)
    return res


def synthesize_insight(
    user_query: str,
    profile_summary: dict[str, Any],
    execution_output: dict[str, Any],
    stdout: str = "",
    critic_feedback: str = "",
    settings: Settings | None = None,
) -> LLMCallResult:
    """Synthesize headline, bulleted insights, and recommended action from sandbox output."""
    cfg = settings or get_settings()

    user_prompt = (
        f"USER QUERY:\n{user_query}\n\n"
        f"DATASET WARNINGS:\n{json.dumps(profile_summary.get('warnings', []), indent=2)}\n\n"
        f"EXECUTION OUTPUT (result dict):\n{json.dumps(execution_output, indent=2)}\n\n"
        f"STDOUT:\n{stdout or '(none)'}\n\n"
        + (f"CRITIC CONTEXT ADDRESSED:\n{critic_feedback}\n" if critic_feedback else "")
    )

    res = invoke_structured_llm(
        model_name=cfg.analyst_model,
        schema=AnalystInsightResponse,
        system_prompt=ANALYST_SYNTHESIS_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        settings=cfg,
        temperature=0.1,
    )
    res.parsed.headline = _strip_colon_prefix(res.parsed.headline)
    res.parsed.draft_insight = [_strip_colon_prefix(b) for b in res.parsed.draft_insight]
    res.parsed.recommended_action = _strip_colon_prefix(res.parsed.recommended_action)
    res.parsed.caveats = [_strip_colon_prefix(c) for c in res.parsed.caveats]
    return res
