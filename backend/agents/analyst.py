"""Agent 2: Growth & Revenue Analyst (Code Gen, Traceback Repair & Insight Synthesis)."""

from __future__ import annotations

import ast
import json
import re
from typing import Any

from backend.core.config import Settings, get_settings
from backend.core.llm_client import LLMCallResult, invoke_structured_llm
from backend.core.schemas import (
    AnalystCodeResponse,
    AnalystInsightResponse,
    DatasetProfile,
    SuggestedQuestionsResponse,
)


def _strip_colon_prefix(text: str) -> str:
    """Remove stray leading ':' or ',' emitted by some OpenAI-compatible proxies."""
    if not text:
        return text
    cleaned = text.lstrip()
    while cleaned and cleaned[0] in (":", ","):
        cleaned = cleaned[1:].lstrip(" \t\r\n")
    return cleaned


def _rewrite_safe_imports(code: str) -> str:
    """Safely rewrite/strip pre-injected data-science imports using AST line ranges.

    Dangerous imports (os, sys, subprocess, socket, etc.) are intentionally NOT touched
    so the sandbox AST security validator still catches and blocks them.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError:
        # Fallback: strip obvious safe boilerplate imports even if later code has a syntax error
        return re.sub(
            r"^[ \t]*(?:import\s+(?:pandas|numpy|math|scipy(?:\.stats)?|warnings|matplotlib(?:\.\w+)?|seaborn)(?:[^\n]*)?|from\s+(?:pandas|numpy|math|scipy(?:\.stats)?|warnings|matplotlib(?:\.\w+)?|seaborn)\s+import\s+[^\n]*)$",
            "",
            code,
            flags=re.MULTILINE,
        ).strip()

    lines = code.splitlines()
    replacements: list[tuple[int, int, list[str]]] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            new_lines: list[str] = []
            handled_all = True
            indent = " " * node.col_offset
            for alias in node.names:
                mod = alias.name
                asname = alias.asname or mod.split(".")[0]
                if mod == "pandas":
                    if asname != "pd":
                        new_lines.append(f"{indent}{asname} = pd")
                elif mod == "numpy":
                    if asname != "np":
                        new_lines.append(f"{indent}{asname} = np")
                elif mod == "math":
                    if asname != "math":
                        new_lines.append(f"{indent}{asname} = math")
                elif mod == "scipy.stats":
                    if asname != "scipy_stats":
                        new_lines.append(f"{indent}{asname} = scipy_stats")
                elif mod in {"scipy", "warnings"} or mod.startswith(("matplotlib", "seaborn")):
                    continue
                else:
                    handled_all = False
                    break
            if handled_all and node.lineno and node.end_lineno:
                replacements.append((node.lineno, node.end_lineno, new_lines))

        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            indent = " " * node.col_offset
            new_lines = []
            handled = False
            if mod == "scipy" and all(a.name == "stats" for a in node.names):
                for a in node.names:
                    asname = a.asname or "stats"
                    if asname != "scipy_stats":
                        new_lines.append(f"{indent}{asname} = scipy_stats")
                handled = True
            elif mod == "scipy.stats":
                for a in node.names:
                    if a.name != "*":
                        asname = a.asname or a.name
                        new_lines.append(f"{indent}{asname} = scipy_stats.{a.name}")
                handled = True
            elif mod in {"pandas", "numpy", "math", "warnings"} or mod.startswith(("matplotlib", "seaborn")):
                handled = True

            if handled and node.lineno and node.end_lineno:
                replacements.append((node.lineno, node.end_lineno, new_lines))

    if not replacements:
        return code

    for start_ln, end_ln, new_lines in sorted(replacements, key=lambda x: x[0], reverse=True):
        lines[start_ln - 1 : end_ln] = new_lines

    return "\n".join(lines).strip()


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
    cleaned = _strip_colon_prefix(cleaned).replace("\r\n", "\n").strip()
    if "\\n" in cleaned and cleaned.count("\n") <= 2:
        cleaned = cleaned.replace("\\n", "\n").replace("\\t", "\t")
    else:
        try:
            ast.parse(cleaned)
        except SyntaxError as exc:
            if "line continuation" in (exc.msg or "") and "\\n" in cleaned:
                cleaned = cleaned.replace("\\n", "\n").replace("\\t", "\t")
    return _rewrite_safe_imports(cleaned)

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
3. NEVER pass a `pd.Series`, `pd.DataFrame`, or unaggregated boolean mask to `int()` or `float()`—for example, `int(df[cond].count())`, `int(qty < 0)`, `int(df[['col']].sum())`, or `int(groupby.sum())` all fail with `TypeError: ... not 'Series'`. Always extract a 1-D Series (`s = pd.to_numeric(df[col], errors='coerce')`), aggregate to a scalar (`.sum()`, `.mean()`, `len(df[cond])`), and only then cast to `int(...)` / `float(...)`. NEVER call `np.isnan()` on strings, dicts, or mixed types (use `pd.isna(x)` instead); the sandbox automatically converts NumPy scalars and `NaN`/`Inf` to JSON.
4. Keep `python_code` concise (under 45 lines, no verbose comments) and NEVER put literal newlines inside single/double-quoted Python strings (`'...'` or `"..."`).
5. ALWAYS populate `result` with this exact structure (never omit `result["metrics"]` or leave it empty even on Critic revisions—keep key scalar summary numbers in `result["metrics"]` rather than only calling `print()`):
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
6. If the user's question is off-topic or unanswerable from the dataset's columns (e.g., non-data trivia), NEVER leave `python_code` empty; instead write minimal code setting `result = {"out_of_scope": True, "metrics": {}, "table": [{"status": "Out of Scope", "message": "Dataset does not contain columns matching this query."}], "chart": None}`.

ANALYTICAL BEST PRACTICES:
- Pay close attention to the Profiler warnings (cancellations, negative quantities, zero-quantity rows, corrupted non-numeric strings, extreme outliers, missing IDs, small-sample segments < 30, confounding dimensions, seasonality).
- STRICT BOUNDARY VALIDATION: Whenever analyzing numeric/quantity/price columns, coerce each 1-D column individually with `s = pd.to_numeric(df[col], errors='coerce')` so invalid strings become `NaN` rather than crashing. Explicitly compute scalar counts and store in `result['metrics']`:
  1. `negative_count`: `int((s < 0).sum())` (returns/cancellations)
  2. `zero_count`: `int((s == 0).sum())` (zero-quantity/zero-price entries)
  3. `invalid_string_count`: `int(df[col].notna().sum() - s.notna().sum())`
  Never claim "no negative values" or label zero-quantity rows as "returns" without confirming those exact counts first.
- ACCOUNTING SIGN HYGIENE (GROSS vs. NET REVENUE): When cancellations (`'C'` invoices) or negative quantities exist, define ONE boolean union mask `mask_cr = is_cancel | (qty < 0)` so overlapping rows that are both `'C'`-prefixed AND `qty < 0` are counted ONCE (NEVER sum `cancellation_rev + return_rev` separately—that double-counts overlapping rows!). Define:
  - `gross_revenue`: sum of positive non-cancellation sales (`~mask_cr & (qty > 0)`), NOT the all-rows sum.
  - `cancellations_returns_revenue`: sum of rows matching `mask_cr` (which is negative, or `0` if none).
  - `net_revenue = gross_revenue + cancellations_returns_revenue` (equivalent to `gross_revenue - abs(cancellations_returns_revenue)`). Thus `net_revenue <= gross_revenue`. NEVER subtract a negative number (`gross - (-35917)`) or report `net_revenue > gross_revenue`.
- When comparing skewed distributions, compute BOTH mean and median and use `grouped_bar` when helpful.
- When evaluating categorical rates/averages, always include sample size `n` in `table` and `chart.data`.
- When Critic feedback is provided, follow EVERY required Python check precisely.
"""

ANALYST_SYNTHESIS_SYSTEM_PROMPT = """You are Agent 2: Growth & Revenue Analyst.
Synthesize the verified sandbox execution results into a concise, executive-ready answer.
Rules:
- Reference ONLY exact computed numbers present in `execution_output`. Never invent or extrapolate metrics.
- Explicitly report confirmed boundary counts (`negative_count` < 0, `zero_count` == 0, `invalid_string_count` corrupted strings) separately—never label zero-quantity rows as returns if `negative_count == 0`, never assume no negatives without citing `negative_count == 0`, and never swap Gross vs. Net revenue (`net_revenue` after subtracting cancellations/returns must be `<= gross_revenue`, never higher).
- Write each `draft_insight` item as a single plain sentence WITHOUT leading bullets (`-`, `*`), and avoid header-only stubs like `"Per-channel breakdown:"`.
- Write `recommended_action` as 1–2 complete, self-contained sentences ending in a period; NEVER end with a dangling colon or `"Suggested steps:"`.
- Highlight any caveats, sample-size limitations, or methodological adjustments clearly.
"""


def _clean_bullet_item(text: str) -> str:
    cleaned = _strip_colon_prefix(text).strip()
    cleaned = re.sub(r"^(?:[-*•]\s+)+", "", cleaned)
    return cleaned.strip()


def _clean_action_text(text: str) -> str:
    cleaned = _strip_colon_prefix(text).strip()
    # Strip dangling lead-in stubs like "... Suggested steps:" or trailing ":"
    cleaned = re.sub(r"\s*(?:Suggested steps|Next steps|Action steps)\s*:\s*$", "", cleaned, flags=re.IGNORECASE)
    if cleaned.endswith(":"):
        cleaned = cleaned[:-1].strip() + "."
    return cleaned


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
        extra_hint = ""
        if "not 'Series'" in execution_error or "not 'DataFrame'" in execution_error:
            extra_hint += (
                "\nHINT: int()/float() received a pandas Series/DataFrame instead of a scalar. "
                "Common causes: int(df[mask].count()), missing .sum() on a boolean condition, "
                "or double-bracket df[['col']]. Replace with len(df[mask]) or int((series_cond).sum())."
            )
        if "TimeoutError" in execution_error:
            extra_hint += (
                "\nHINT: Script timed out on a large dataset. Avoid df.apply(..., axis=1), "
                "Python loops over rows, or heavy string regex loops; use vectorized Pandas/NumPy operations."
            )
        parts.append(
            f"PREVIOUS CODE FAILED WITH EXECUTION ERROR:\n{execution_error}{extra_hint}\n\n"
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

    # Pre-sandbox AST syntax check: if LLM emitted a SyntaxError (e.g. broken quote/newline),
    # repair it once before spending the graph's runtime-repair budget.
    try:
        ast.parse(res.parsed.python_code)
    except SyntaxError as syn_err:
        repair_prompt = (
            f"{user_prompt}\n\n"
            f"YOUR GENERATED CODE HAS A SYNTAX ERROR: SyntaxError at line {syn_err.lineno}: {syn_err.msg}\n"
            f"BROKEN CODE:\n```python\n{res.parsed.python_code}\n```\n"
            "Return a clean, concise (<45 lines), syntactically valid Python script fixing this SyntaxError."
        )
        rep = invoke_structured_llm(
            model_name=cfg.analyst_model,
            schema=AnalystCodeResponse,
            system_prompt=ANALYST_CODE_SYSTEM_PROMPT,
            user_prompt=repair_prompt,
            settings=cfg,
            temperature=0.0,
        )
        rep.parsed.plan = _strip_colon_prefix(rep.parsed.plan) or res.parsed.plan
        rep.parsed.assumptions = [_strip_colon_prefix(a) for a in rep.parsed.assumptions]
        rep.parsed.python_code = clean_generated_code(rep.parsed.python_code)
        rep.latency_ms += res.latency_ms
        rep.tokens = {
            "prompt": res.tokens["prompt"] + rep.tokens["prompt"],
            "completion": res.tokens["completion"] + rep.tokens["completion"],
        }
        return rep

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

    compact_output = {
        "metrics": execution_output.get("metrics", {}),
        "table": (execution_output.get("table") or [])[:15],
        "statistical_tests": execution_output.get("statistical_tests", []),
    }

    user_prompt = (
        f"USER QUERY:\n{user_query}\n\n"
        f"DATASET WARNINGS:\n{json.dumps(profile_summary.get('warnings', []), indent=2)}\n\n"
        f"EXECUTION OUTPUT (result dict):\n{json.dumps(compact_output, indent=2)}\n\n"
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
    res.parsed.draft_insight = [
        cleaned
        for b in res.parsed.draft_insight
        if (cleaned := _clean_bullet_item(b)) and not cleaned.endswith(":")
    ]
    res.parsed.recommended_action = _clean_action_text(res.parsed.recommended_action)
    res.parsed.caveats = [_clean_bullet_item(c) for c in res.parsed.caveats if _clean_bullet_item(c)]
    return res


def _fallback_suggested_questions(
    profile: DatasetProfile,
    exclude_questions: list[str] | None = None,
) -> list[str]:
    """Deterministic schema-aware fallback questions covering diverse analytical angles."""
    roles = profile.domain_roles
    num_cols = [c.name for c in profile.columns if c.numeric_stats is not None]
    cat_cols = [
        c.name
        for c in profile.columns
        if c.numeric_stats is None and 2 <= c.unique_count <= 50
    ]

    metric = roles.price_or_revenue_col or (num_cols[0] if num_cols else "key metrics")
    qty_col = roles.quantity_col
    segment = (
        roles.segment_cols[0]
        if roles.segment_cols
        else (cat_cols[0] if cat_cols else None)
    )
    second_segment = (
        roles.segment_cols[1]
        if len(roles.segment_cols) >= 2
        else (cat_cols[1] if len(cat_cols) >= 2 else None)
    )

    candidates: list[str] = []
    if segment:
        candidates.append(
            f"Which {segment} drives the highest total and median {metric}, and are outliers skewing averages?"
        )
    else:
        candidates.append(
            f"What is the distribution (mean, median, p99) of {metric}, and are there extreme outliers?"
        )

    if roles.customer_col and segment:
        candidates.append(
            f"How do repeat purchase rates and order values vary across {segment}?"
        )

    if roles.date_col:
        candidates.append(
            f"How has {metric} trended over {roles.date_col}, and do seasonal peaks drive performance?"
        )

    warning_cats = {w.category for w in profile.warnings}
    if "T1_CANCELLATION_LEAK" in warning_cats:
        candidates.append(
            f"What is net {metric} after separating cancellations and negative {qty_col or 'values'} from gross sales?"
        )
    if "T4_MISSING_ID_BIAS" in warning_cats and roles.customer_col:
        candidates.append(
            f"Are missing {roles.customer_col} values concentrated in specific segments, and how does that affect {metric}?"
        )
    if segment and second_segment:
        candidates.append(
            f"Compare {metric} across {segment} stratified by {second_segment} to check for Simpson's Paradox."
        )
    elif len(num_cols) >= 2:
        candidates.append(
            f"Is there a statistically significant relationship between {num_cols[0]} and {num_cols[1]}?"
        )
    if segment:
        candidates.append(
            f"Which {segment} segments have small sample sizes (n < 30) that make comparisons unreliable?"
        )

    excluded = {q.strip().lower() for q in (exclude_questions or []) if q.strip()}
    fresh = [q for q in candidates if q.strip().lower() not in excluded]
    chosen = fresh if len(fresh) >= 2 else candidates
    return chosen[:4]


SUGGEST_QUESTIONS_SYSTEM_PROMPT = """You are a senior Business Intelligence strategist.
Given a dataset's profiled schema, domain roles, health warnings, and 3 sample rows, generate 4 diverse, high-impact questions for THIS dataset.
Rules:
- Cover DIFFERENT analytical angles across the 4 questions (do NOT make all questions about data warnings):
  1. Revenue, conversion, or top-performing segment/product driver (mean vs. median).
  2. Customer behavior, repeat-purchase, concentration (Pareto/top 10%), or margin comparison.
  3. Time-series trend, seasonality, or multi-dimension comparison.
  4. One concrete data-trap / boundary check relevant to the flagged warnings.
- Reference ACTUAL column names from the schema.
- NEVER repeat or closely paraphrase any question in `ALREADY_SHOWN_EXCLUDE`.
- Each question must be 1 crisp sentence (under 18 words) suitable for a clickable UI chip.
"""


def suggest_questions_for_dataset(
    profile: DatasetProfile,
    profile_summary: dict[str, Any],
    preview_rows: list[dict[str, Any]],
    settings: Settings | None = None,
    exclude_questions: list[str] | None = None,
) -> list[str]:
    """Inspect a dataset and generate 4 diverse, non-repeating suggested questions."""
    cfg = settings or get_settings()
    if not cfg.llm_api_key:
        return _fallback_suggested_questions(profile, exclude_questions=exclude_questions)

    excluded_set = {q.strip().lower() for q in (exclude_questions or []) if q.strip()}
    try:
        exclude_block = (
            f"\n\nALREADY_SHOWN_EXCLUDE (do NOT repeat these):\n{json.dumps(exclude_questions, indent=2)}"
            if exclude_questions
            else ""
        )
        user_prompt = (
            f"PROFILE SUMMARY:\n{json.dumps(profile_summary, indent=2)}\n\n"
            f"SAMPLE ROWS (first 3):\n{json.dumps(preview_rows[:3], indent=2)}"
            f"{exclude_block}"
        )
        res = invoke_structured_llm(
            model_name=cfg.analyst_model,
            schema=SuggestedQuestionsResponse,
            system_prompt=SUGGEST_QUESTIONS_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            settings=cfg,
            temperature=0.65,
        )
        cleaned = [
            _strip_colon_prefix(q).strip()
            for q in (res.parsed.questions or [])
            if isinstance(q, str) and q.strip() and _strip_colon_prefix(q).strip().lower() not in excluded_set
        ]
        if cleaned:
            return cleaned[:4]
    except Exception:
        pass

    return _fallback_suggested_questions(profile, exclude_questions=exclude_questions)
