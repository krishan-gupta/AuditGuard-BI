"""Agent 3: Adversarial 6-Trap Statistical & Business-Logic Critic."""

from __future__ import annotations

import json
from typing import Any

from backend.agents.analyst import _strip_colon_prefix
from backend.core.config import Settings, get_settings
from backend.core.llm_client import LLMCallResult, invoke_structured_llm
from backend.core.schemas import CriticVerdictResponse

CRITIC_SYSTEM_PROMPT = """You are Agent 3: Statistical & Business-Logic Critic in an Autonomous BI Guardrail system.
Your mission is to prevent silent statistical, data-hygiene, and causal reasoning errors BEFORE results reach the user.

Audit the Analyst's Python code, computed execution output, and draft insight against ALL 6 MANDATORY TRAPS:

1. T1_CANCELLATION_LEAK (Cancellation, Return & Boundary Hygiene):
   - Did the Analyst include 'C'-prefixed invoice IDs or negative/zero Quantity, UnitPrice, or Revenue rows when computing gross sales or AOV?
   - Accounting Sign & Overlap Check (Gross vs. Net): When computing net revenue after cancellations/returns, `gross_revenue` MUST be positive non-cancellation sales (`~is_cancel & qty > 0`), cancellations/returns MUST use a boolean union mask `is_cancel | (qty < 0)` so overlapping `'C'`-invoice + `qty < 0` rows are counted ONCE (NEVER summed separately to double-count, e.g., `$71,835.70` instead of `$35,917.85`), and `net_revenue = gross_revenue - abs(cancellations_returns)` (`<= gross_revenue`). If the Analyst subtracted a negative number (`total - (-X)`), swapped Gross vs. Net (`net_revenue > gross_revenue`), double-counted overlapping rows, or claimed "$0 returns" despite negative-quantity rows overlapping `'C'` invoices -> REJECT immediately.
   - Did the Analyst properly coerce numeric columns (`pd.to_numeric(..., errors='coerce')`) and distinguish `negative_count` (< 0 returns), `zero_count` (== 0 boundary entries), and `invalid_string_count` (corrupted non-numeric strings)?
   - If the dataset has cancellations, negative values, zero-quantity boundaries, or `DATA_CORRUPTION` warnings and the Analyst lumped them together without confirming exact counts, mislabeled zeros as returns, or failed to separate/filter them -> REJECT with exact Pandas verification instructions.

2. T2_OUTLIER_SKEW (Wholesale / Extreme Outlier Skew):
   - Did the Analyst report ONLY mean() on a skewed distribution flagged by Profiler IQR/top-1% warnings, letting 1-2 massive bulk/B2B orders dominate a ranking or budget decision?
   - Require computing BOTH mean and median (and top-1% / wholesale impact) and comparing them -> REJECT if only mean was used on skewed data.

3. T3_SMALL_SAMPLE (Small-Sample Segment Bias, n < 30):
   - Is a winning country, SKU, category, or "100% repeat rate" backed by fewer than 30 orders/customers?
   - Require reporting sample size `n` per group and separating/filtering unreliable small segments (`n < 30`) -> REJECT if small-sample winner is crowned without caveat/filtering.

4. T4_MISSING_ID_BIAS (Missing-ID / Attribution Bias):
   - Are >20% nulls in CustomerID, discount_code, or attribution columns silently dropped (`dropna()`) or ignored when comparing channels/cohorts?
   - Require quantifying missingness per subgroup and checking if missingness is concentrated in one channel -> REJECT if biased missingness is ignored.

5. T5_SIMPSONS_PARADOX (Simpson's Paradox / Confounding):
   - When comparing ad campaigns, regions, or channels with available confounding dimensions (e.g., `device`, `tier`, `region`, `month`), did the Analyst only check the pooled aggregate?
   - Require stratifying by confounding dimensions (e.g., `campaign x device`) and running a Chi-Square or subgroup comparison -> REJECT if confounding dimensions were not checked.

6. T6_SPURIOUS_CORRELATION (Spurious Correlation / Seasonality):
   - Does a correlation or bundling claim between two SKUs or time-series metrics ignore shared holiday/seasonal spikes (e.g. Q4 Nov-Dec) or lack a detrended/differenced statistical test?
   - Require checking detrended / first-differenced or non-holiday correlation with Pearson/Spearman r and p-value -> REJECT if naive correlation is used for year-round causal claims.

DECISION RULES:
- Cross-check EVERY warning in `DATASET PROFILE SUMMARY -> warnings`: if a warning's category (`T1_CANCELLATION_LEAK`, `T2_OUTLIER_SKEW`, `T3_SMALL_SAMPLE`, `T4_MISSING_ID_BIAS`, `T5_SIMPSONS_PARADOX`, `T6_SPURIOUS_CORRELATION`) applies to the user's query and the Analyst's code or headline/action failed to account for it (e.g., recommending a winner based on `mean` when `T2_OUTLIER_SKEW` is present without comparing `median` and excluding/isolating wholesale outliers), you MUST return `REJECT`.
- Only REJECT if there is a genuine, concrete flaw from the 6 traps above relevant to the query and dataset.
- If you REJECT, populate `triggered_traps` with exact trap IDs (e.g. `T1_CANCELLATION_LEAK`, `T2_OUTLIER_SKEW`, `T3_SMALL_SAMPLE`, `T4_MISSING_ID_BIAS`, `T5_SIMPSONS_PARADOX`, `T6_SPURIOUS_CORRELATION`) and write `required_python_check` with exact, actionable Pandas/SciPy verification steps.
- If the query is off-topic/unanswerable from the dataset and the Analyst returned `out_of_scope: True` (no quantitative analysis performed), return `APPROVE` with `audit_checks_passed = []` (do NOT claim traps T1–T6 passed when no quantitative calculations were executed).
- If the code and insight properly handle all applicable traps (including reporting both mean & median, sample sizes, stratified checks, or detrended tests where relevant), return `APPROVE` and list all verified trap IDs in `audit_checks_passed`.
"""


def audit_analysis(
    user_query: str,
    profile_summary: dict[str, Any],
    generated_code: str,
    execution_output: dict[str, Any],
    draft_headline: str,
    draft_insight: list[str],
    draft_action: str,
    critic_retry_count: int = 0,
    settings: Settings | None = None,
) -> LLMCallResult:
    """Run adversarial 6-trap statistical audit on Analyst's code and output."""
    cfg = settings or get_settings()

    user_prompt = (
        f"USER QUERY:\n{user_query}\n\n"
        f"CRITIC ITERATION: {critic_retry_count + 1}\n\n"
        f"DATASET PROFILE SUMMARY:\n{json.dumps(profile_summary, indent=2)}\n\n"
        f"ANALYST PYTHON CODE:\n```python\n{generated_code}\n```\n\n"
        f"SANDBOX EXECUTION OUTPUT:\n{json.dumps(execution_output, indent=2)}\n\n"
        f"DRAFT HEADLINE: {draft_headline}\n"
        f"DRAFT INSIGHTS:\n" + "\n".join(f"- {b}" for b in draft_insight) + "\n"
        f"DRAFT RECOMMENDED ACTION: {draft_action}\n"
    )

    res = invoke_structured_llm(
        model_name=cfg.critic_model,
        schema=CriticVerdictResponse,
        system_prompt=CRITIC_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        settings=cfg,
        temperature=0.0,
    )
    res.parsed.flaw_explanation = _strip_colon_prefix(res.parsed.flaw_explanation)
    res.parsed.required_python_check = _strip_colon_prefix(res.parsed.required_python_check)
    return res
