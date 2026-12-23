"""Agent 1: Deterministic Schema-Agnostic + E-Commerce / Ad-Spend Data Profiler."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.sandbox import sanitize_json
from backend.schemas import (
    ColumnProfile,
    DatasetProfile,
    DomainRoles,
    HealthWarning,
    NumericStats,
    SmallSampleInfo,
)

ROLE_PATTERNS = {
    "invoice_col": re.compile(r"(invoice|order_id|txn|transaction)", re.IGNORECASE),
    "quantity_col": re.compile(r"(qty|quantity|units)", re.IGNORECASE),
    "price_or_revenue_col": re.compile(
        r"(unitprice|price|revenue|amount|spend|cost|sales)", re.IGNORECASE
    ),
    "customer_col": re.compile(r"(customer|user_id|client|buyer)", re.IGNORECASE),
    "date_col": re.compile(r"(date|time|month|week|day)", re.IGNORECASE),
    "segment_cols": re.compile(
        r"(country|region|device|channel|campaign|tier|category|platform)", re.IGNORECASE
    ),
}


def load_csv_robust(csv_path: str | Path) -> tuple[pd.DataFrame, str]:
    """Load CSV with UTF-8 first, falling back to Latin-1 with replacement."""
    path = Path(csv_path)
    try:
        df = pd.read_csv(path, encoding="utf-8")
        return df, "utf-8"
    except UnicodeDecodeError:
        df = pd.read_csv(path, encoding="latin-1", encoding_errors="replace")
        return df, "latin-1"


def _compute_numeric_stats(series: pd.Series) -> NumericStats:
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return NumericStats()

    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    lower_bound = q1 - 1.5 * iqr
    upper_bound = q3 + 1.5 * iqr

    outlier_count = int(((clean < lower_bound) | (clean > upper_bound)).sum())
    negative_count = int((clean < 0).sum())
    zero_count = int((clean == 0).sum())

    return NumericStats(
        min=sanitize_json(float(clean.min())),
        max=sanitize_json(float(clean.max())),
        mean=sanitize_json(round(float(clean.mean()), 4)),
        median=sanitize_json(round(float(clean.median()), 4)),
        std=sanitize_json(round(float(clean.std(ddof=1)), 4)) if len(clean) > 1 else 0.0,
        q1=sanitize_json(round(q1, 4)),
        q3=sanitize_json(round(q3, 4)),
        iqr=sanitize_json(round(iqr, 4)),
        outlier_count=outlier_count,
        negative_count=negative_count,
        zero_count=zero_count,
    )


def _detect_domain_roles(columns: list[str]) -> DomainRoles:
    roles = DomainRoles()
    for col in columns:
        if roles.invoice_col is None and ROLE_PATTERNS["invoice_col"].search(col):
            roles.invoice_col = col
        if roles.quantity_col is None and ROLE_PATTERNS["quantity_col"].search(col):
            roles.quantity_col = col
        if roles.price_or_revenue_col is None and ROLE_PATTERNS[
            "price_or_revenue_col"
        ].search(col):
            roles.price_or_revenue_col = col
        if roles.customer_col is None and ROLE_PATTERNS["customer_col"].search(col):
            roles.customer_col = col
        if roles.date_col is None and ROLE_PATTERNS["date_col"].search(col):
            roles.date_col = col
        if ROLE_PATTERNS["segment_cols"].search(col):
            roles.segment_cols.append(col)
    return roles


def profile_dataframe(df: pd.DataFrame, encoding_used: str = "utf-8") -> DatasetProfile:
    """Run deterministic generic + heuristic domain profiling on a DataFrame."""
    row_count = int(len(df))
    col_count = int(len(df.columns))
    duplicate_count = int(df.duplicated().sum()) if row_count > 0 else 0
    duplicate_pct = round((duplicate_count / row_count) * 100, 2) if row_count > 0 else 0.0

    roles = _detect_domain_roles(list(df.columns))
    col_profiles: list[ColumnProfile] = []
    warnings: list[HealthWarning] = []

    role_lookup: dict[str, str] = {}
    if roles.invoice_col:
        role_lookup[roles.invoice_col] = "invoice"
    if roles.quantity_col:
        role_lookup[roles.quantity_col] = "quantity"
    if roles.price_or_revenue_col:
        role_lookup[roles.price_or_revenue_col] = "price_or_revenue"
    if roles.customer_col:
        role_lookup[roles.customer_col] = "customer"
    if roles.date_col:
        role_lookup[roles.date_col] = "date"
    for seg in roles.segment_cols:
        role_lookup.setdefault(seg, "segment")

    for col in df.columns:
        series = df[col]
        null_count = int(series.isna().sum())
        null_pct = round((null_count / row_count) * 100, 2) if row_count > 0 else 0.0
        non_null = series.dropna()
        unique_count = int(non_null.nunique())
        sample_vals = sanitize_json(non_null.head(5).tolist())

        numeric_stats: NumericStats | None = None
        small_sample_info: SmallSampleInfo | None = None

        if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
            numeric_stats = _compute_numeric_stats(series)
        elif unique_count <= 50 and unique_count > 0:
            vc = non_null.astype(str).value_counts()
            tiny = vc[vc < 30]
            if len(tiny) > 0:
                examples = [
                    {"value": str(idx), "count": int(cnt)}
                    for idx, cnt in tiny.head(5).items()
                ]
                small_sample_info = SmallSampleInfo(
                    tiny_segment_count=int(len(tiny)),
                    examples=examples,
                )

        col_profiles.append(
            ColumnProfile(
                name=str(col),
                dtype=str(series.dtype),
                null_count=null_count,
                null_pct=null_pct,
                unique_count=unique_count,
                sample_values=sample_vals,
                numeric_stats=numeric_stats,
                small_sample_info=small_sample_info,
                role=role_lookup.get(str(col)),
            )
        )

    # --- Domain & Statistical Health Warnings ---
    # 1. Cancellations & Returns (T1_CANCELLATION_LEAK)
    cancel_count = 0
    neg_qty_count = 0
    affected_t1: list[str] = []

    if roles.invoice_col and roles.invoice_col in df.columns:
        inv_str = df[roles.invoice_col].dropna().astype(str).str.strip()
        cancel_count = int(inv_str.str.upper().str.startswith("C").sum())
        if cancel_count > 0:
            affected_t1.append(roles.invoice_col)

    if roles.quantity_col and roles.quantity_col in df.columns:
        qty_num = pd.to_numeric(df[roles.quantity_col], errors="coerce")
        neg_qty_count = int((qty_num <= 0).sum())
        if neg_qty_count > 0:
            affected_t1.append(roles.quantity_col)

    if cancel_count > 0 or neg_qty_count > 0:
        parts = []
        if cancel_count > 0:
            parts.append(f"{cancel_count} 'C'-prefixed cancellation invoices")
        if neg_qty_count > 0:
            parts.append(f"{neg_qty_count} non-positive quantity rows")
        warnings.append(
            HealthWarning(
                id="warn_cancellations",
                severity="critical",
                category="T1_CANCELLATION_LEAK",
                title=f"Cancellation & Return Rows Detected ({' & '.join(parts)})",
                detail=(
                    "Including cancellation invoices or negative/zero quantities in gross sales or AOV "
                    "calculations silently corrupts revenue metrics. Separate gross sales from returns or filter them out."
                ),
                affected_columns=affected_t1,
            )
        )

    # 2. Missing Customer / Attribution IDs (T4_MISSING_ID_BIAS)
    for cp in col_profiles:
        is_id_or_attr = (
            cp.name == roles.customer_col
            or "discount" in cp.name.lower()
            or "utm" in cp.name.lower()
            or "source" in cp.name.lower()
        )
        if cp.null_pct > 20.0 and (is_id_or_attr or cp.null_pct > 25.0):
            warnings.append(
                HealthWarning(
                    id=f"warn_missing_{cp.name}",
                    severity="warning",
                    category="T4_MISSING_ID_BIAS",
                    title=f"{cp.null_pct}% Missing {cp.name} ({cp.null_count:,} rows)",
                    detail=(
                        f"High missingness in '{cp.name}'. Dropping nulls silently (dropna) can bias "
                        "cohort, repeat-rate, or attribution metrics if missingness is concentrated in one channel."
                    ),
                    affected_columns=[cp.name],
                )
            )

    # 3. Extreme Wholesale / IQR Outliers (T2_OUTLIER_SKEW)
    for cp in col_profiles:
        if cp.numeric_stats and cp.numeric_stats.iqr is not None:
            series_num = pd.to_numeric(df[cp.name], errors="coerce").dropna()
            if series_num.empty:
                continue
            extreme_thresh = cp.numeric_stats.q3 + 3.0 * cp.numeric_stats.iqr
            extreme_count = int((series_num > extreme_thresh).sum())
            # Also check top-1% share for positive revenue/price/quantity columns
            pos_vals = series_num[series_num > 0]
            top1_share = 0.0
            if len(pos_vals) >= 20 and pos_vals.sum() > 0:
                k = max(1, int(len(pos_vals) * 0.01))
                top1_share = round(float(pos_vals.nlargest(k).sum() / pos_vals.sum() * 100), 1)

            if (extreme_count > 0 or cp.numeric_stats.outlier_count > 0) and (
                cp.role in {"quantity", "price_or_revenue"} or top1_share >= 15.0 or extreme_count >= 5
            ):
                warnings.append(
                    HealthWarning(
                        id=f"warn_outlier_{cp.name}",
                        severity="warning",
                        category="T2_OUTLIER_SKEW",
                        title=(
                            f"Extreme Outliers in {cp.name} "
                            f"(Max: {cp.numeric_stats.max:,.2f} vs Median: {cp.numeric_stats.median:,.2f})"
                        ),
                        detail=(
                            f"{cp.numeric_stats.outlier_count} IQR outliers ({extreme_count} extreme > Q3+3*IQR). "
                            + (f"Top 1% of positive rows account for {top1_share}% of total sum. " if top1_share > 0 else "")
                            + "Always compare Mean vs. Median."
                        ),
                        affected_columns=[cp.name],
                    )
                )

    # 4. Small-Sample Segments (T3_SMALL_SAMPLE)
    for cp in col_profiles:
        if cp.small_sample_info and cp.small_sample_info.tiny_segment_count > 0:
            ex_text = ", ".join(
                f"{e['value']} (n={e['count']})" for e in cp.small_sample_info.examples[:3]
            )
            warnings.append(
                HealthWarning(
                    id=f"warn_small_n_{cp.name}",
                    severity="info",
                    category="T3_SMALL_SAMPLE",
                    title=(
                        f"{cp.small_sample_info.tiny_segment_count} '{cp.name}' Segments Have < 30 Rows"
                    ),
                    detail=(
                        f"Small-sample segments (e.g., {ex_text}) carry high variance and can produce "
                        "misleading 0% or 100% rates."
                    ),
                    affected_columns=[cp.name],
                )
            )

    # 5. Confounding / Simpson's Paradox Dimensions (T5_SIMPSONS_PARADOX)
    if len(roles.segment_cols) >= 2:
        warnings.append(
            HealthWarning(
                id="warn_confounding_dims",
                severity="info",
                category="T5_SIMPSONS_PARADOX",
                title=f"Multiple Slicing Dimensions ({', '.join(roles.segment_cols[:4])})",
                detail=(
                    "Pooled aggregates across campaigns, regions, or categories may reverse when stratified "
                    "by confounding dimensions (Simpson's Paradox)."
                ),
                affected_columns=roles.segment_cols,
            )
        )

    # 6. Duplicate Rows
    if duplicate_count > 0:
        warnings.append(
            HealthWarning(
                id="warn_duplicates",
                severity="info",
                category="DATA_QUALITY",
                title=f"{duplicate_count:,} Exact Duplicate Rows ({duplicate_pct}%)",
                detail="Duplicate rows may inflate order counts or revenue if not intentional.",
                affected_columns=[],
            )
        )

    # 7. Date Coverage / Seasonality (T6_SPURIOUS_CORRELATION)
    if roles.date_col and roles.date_col in df.columns:
        parsed_dates = pd.to_datetime(df[roles.date_col], errors="coerce").dropna()
        if not parsed_dates.empty:
            min_d = parsed_dates.min().strftime("%Y-%m-%d")
            max_d = parsed_dates.max().strftime("%Y-%m-%d")
            months = int(parsed_dates.dt.to_period("M").nunique())
            warnings.append(
                HealthWarning(
                    id="warn_date_range",
                    severity="info",
                    category="T6_SPURIOUS_CORRELATION",
                    title=f"Time-Series Span: {min_d} to {max_d} ({months} months)",
                    detail=(
                        "Time-based metrics and cross-SKU correlations should control for shared seasonality "
                        "or holiday spikes."
                    ),
                    affected_columns=[roles.date_col],
                )
            )

    return DatasetProfile(
        row_count=row_count,
        col_count=col_count,
        duplicate_count=duplicate_count,
        duplicate_pct=duplicate_pct,
        columns=col_profiles,
        domain_roles=roles,
        warnings=warnings,
        encoding_used=encoding_used,
    )


def profile_csv(csv_path: str | Path) -> tuple[DatasetProfile, list[dict[str, Any]]]:
    """Load a CSV file, profile it, and return (DatasetProfile, preview_rows)."""
    df, encoding_used = load_csv_robust(csv_path)
    profile = profile_dataframe(df, encoding_used=encoding_used)
    preview_rows = sanitize_json(df.head(15).to_dict(orient="records"))
    return profile, preview_rows


def compact_profile_for_prompt(profile: DatasetProfile) -> dict[str, Any]:
    """Produce a compact JSON-serializable summary of DatasetProfile for LLM prompts."""
    return {
        "row_count": profile.row_count,
        "col_count": profile.col_count,
        "duplicate_count": profile.duplicate_count,
        "domain_roles": profile.domain_roles.model_dump(),
        "columns": [
            {
                "name": c.name,
                "dtype": c.dtype,
                "null_pct": c.null_pct,
                "unique_count": c.unique_count,
                "role": c.role,
                "numeric_stats": c.numeric_stats.model_dump() if c.numeric_stats else None,
                "small_samples": c.small_sample_info.model_dump() if c.small_sample_info else None,
            }
            for c in profile.columns
        ],
        "warnings": [
            {
                "severity": w.severity,
                "category": w.category,
                "title": w.title,
                "affected_columns": w.affected_columns,
            }
            for w in profile.warnings
        ],
    }
