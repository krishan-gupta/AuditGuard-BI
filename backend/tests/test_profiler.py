"""Tests for Agent 1 deterministic data profiler."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from backend.agents.profiler import profile_csv


def test_profiler_detects_uci_style_traps(tmp_path: Path):
    rows = []
    # 50 normal UK orders
    for i in range(50):
        rows.append(
            {
                "InvoiceNo": f"536{i:03d}",
                "Quantity": 3,
                "UnitPrice": 10.0,
                "CustomerID": 12345 + i,
                "Country": "United Kingdom",
            }
        )
    # 5 cancellations
    for i in range(5):
        rows.append(
            {
                "InvoiceNo": f"C537{i:03d}",
                "Quantity": -5,
                "UnitPrice": 10.0,
                "CustomerID": None,
                "Country": "United Kingdom",
            }
        )
    # 20 rows missing CustomerID + 2 wholesale outliers + 2 small-sample country rows
    for i in range(20):
        rows.append(
            {
                "InvoiceNo": f"538{i:03d}",
                "Quantity": 5000 if i < 2 else 2,
                "UnitPrice": 12.0,
                "CustomerID": None,
                "Country": "Singapore" if i < 2 else "Germany",
            }
        )

    csv_path = tmp_path / "messy_uci.csv"
    pd.DataFrame(rows).to_csv(csv_path, index=False)

    profile, preview = profile_csv(csv_path)
    assert profile.row_count == 75
    assert len(preview) == 15

    categories = {w.category for w in profile.warnings}
    assert "T1_CANCELLATION_LEAK" in categories
    assert "T4_MISSING_ID_BIAS" in categories
    assert "T2_OUTLIER_SKEW" in categories
    assert "T3_SMALL_SAMPLE" in categories
    assert profile.domain_roles.invoice_col == "InvoiceNo"
    assert profile.domain_roles.quantity_col == "Quantity"
    assert profile.domain_roles.customer_col == "CustomerID"
