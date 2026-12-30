"""Pydantic schemas for Profiler, Sandbox, Agents, Charts, and FastAPI."""

from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class NumericStats(BaseModel):
    min: float | None = None
    max: float | None = None
    mean: float | None = None
    median: float | None = None
    std: float | None = None
    q1: float | None = None
    q3: float | None = None
    iqr: float | None = None
    outlier_count: int = 0
    negative_count: int = 0
    zero_count: int = 0
    invalid_string_count: int = 0


class SmallSampleInfo(BaseModel):
    tiny_segment_count: int = 0
    examples: list[dict[str, Any]] = Field(default_factory=list)


class ColumnProfile(BaseModel):
    name: str
    dtype: str
    null_count: int
    null_pct: float
    unique_count: int
    sample_values: list[Any] = Field(default_factory=list)
    numeric_stats: NumericStats | None = None
    small_sample_info: SmallSampleInfo | None = None
    role: str | None = None


class HealthWarning(BaseModel):
    id: str
    severity: Literal["critical", "warning", "info"]
    category: str
    title: str
    detail: str
    affected_columns: list[str] = Field(default_factory=list)


class DomainRoles(BaseModel):
    invoice_col: str | None = None
    quantity_col: str | None = None
    price_or_revenue_col: str | None = None
    customer_col: str | None = None
    date_col: str | None = None
    segment_cols: list[str] = Field(default_factory=list)


class DatasetProfile(BaseModel):
    row_count: int
    col_count: int
    duplicate_count: int
    duplicate_pct: float
    columns: list[ColumnProfile]
    domain_roles: DomainRoles
    warnings: list[HealthWarning] = Field(default_factory=list)
    encoding_used: str = "utf-8"


class SandboxResult(BaseModel):
    success: bool
    stdout: str = ""
    result: dict[str, Any] = Field(default_factory=dict)
    error_type: str | None = None
    error_message: str | None = None
    traceback: str | None = None
    latency_ms: int = 0


class ChartSpec(BaseModel):
    type: Literal["bar", "grouped_bar", "line", "scatter"] = "bar"
    title: str = ""
    x_key: str = ""
    y_keys: list[str] = Field(default_factory=list)
    y_labels: dict[str, str] = Field(default_factory=dict)
    data: list[dict[str, Any]] = Field(default_factory=list)


class AnalystCodeResponse(BaseModel):
    plan: str = Field(description="1-2 sentence analytical plan")
    assumptions: list[str] = Field(
        default_factory=list, description="List of filters or definitions applied"
    )
    python_code: str = Field(
        description="Clean Python script using only df, pd, np, scipy_stats, math and populating result"
    )


class AnalystInsightResponse(BaseModel):
    headline: str = Field(description="1-sentence direct business answer")
    draft_insight: list[str] = Field(
        default_factory=list,
        description="2-4 concise data-backed bullet points referencing computed numbers",
    )
    recommended_action: str = Field(
        description="Concrete budget/ops action or caution"
    )
    caveats: list[str] = Field(
        default_factory=list, description="Data limitations noticed"
    )


class CriticVerdictResponse(BaseModel):
    verdict: Literal["APPROVE", "REJECT"]
    triggered_traps: list[str] = Field(default_factory=list)
    severity: Literal["none", "low", "medium", "high"] = "none"
    flaw_explanation: str
    required_python_check: str = ""
    audit_checks_passed: list[str] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    session_id: str
    query: str
    include_baseline: bool = False


class ExportMarkdownRequest(BaseModel):
    session_id: str
    query: str
    profile: dict[str, Any]
    final_report: dict[str, Any]
    trace_events: list[dict[str, Any]] = Field(default_factory=list)


class SuggestedQuestionsResponse(BaseModel):
    questions: list[str] = Field(
        description="4 diverse, specific business intelligence & data-audit questions tailored to this dataset's columns and warnings"
    )


class SuggestQuestionsRequest(BaseModel):
    exclude_questions: list[str] = Field(default_factory=list)
