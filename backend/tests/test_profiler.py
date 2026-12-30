"""Tests for Agent 1 deterministic data profiler."""

from __future__ import annotations

from pathlib import Path
import io
from unittest.mock import patch

import pandas as pd
from fastapi.testclient import TestClient

from backend.agents.profiler import profile_csv
from backend.main import app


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


def test_excel_upload_generates_tailored_questions():
    df = pd.DataFrame(
        {
            "campaign": ["TikTok", "TikTok", "Search", "Search", "Email"],
            "device": ["Mobile", "Desktop", "Mobile", "Desktop", "Desktop"],
            "ad_spend": [120.0, 250.0, 400.0, 500.0, 9000.0],
            "conversions": [4, 10, 12, 20, 45],
        }
    )
    buf = io.BytesIO()
    df.to_excel(buf, index=False)

    client = TestClient(app)
    with patch("backend.agents.analyst.invoke_structured_llm", side_effect=RuntimeError("offline")):
        resp = client.post(
            "/api/datasets/upload",
            files={
                "file": (
                    "ad_performance.xlsx",
                    buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )

    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["filename"] == "ad_performance.xlsx"
    assert data["profile"]["row_count"] == 5
    queries = data["suggested_queries"]
    assert len(queries) >= 2
    joined = " ".join(queries).lower()
    assert "ad_spend" in joined or "campaign" in joined


def test_excel_upload_picks_first_non_empty_sheet_and_enforces_streaming_limit(monkeypatch):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame().to_excel(writer, sheet_name="EmptyCover", index=False)
        pd.DataFrame({"region": ["North", "South"], "revenue": [150.0, 250.0]}).to_excel(
            writer, sheet_name="SalesData", index=False
        )

    client = TestClient(app)
    with patch("backend.agents.analyst.invoke_structured_llm", side_effect=RuntimeError("offline")):
        resp = client.post(
            "/api/datasets/upload",
            files={
                "file": (
                    "multisheet.xlsx",
                    buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
    assert resp.status_code == 200, resp.text
    assert resp.json()["profile"]["row_count"] == 2
    assert [c["name"] for c in resp.json()["profile"]["columns"]] == ["region", "revenue"]

    monkeypatch.setenv("MAX_UPLOAD_MB", "0")
    resp_too_large = client.post(
        "/api/datasets/upload",
        files={
            "file": (
                "multisheet.xlsx",
                buf.getvalue(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert resp_too_large.status_code == 413


def test_profiler_ignores_id_codes_like_stockcode_and_concats_matching_sheets():
    buf = io.BytesIO()
    df1 = pd.DataFrame(
        {
            "Invoice": ["536365", "536366"],
            "StockCode": ["22423", "85123A"],
            "Quantity": [6, 2],
            "Price": [12.5, 4.0],
        }
    )
    df2 = pd.DataFrame(
        {
            "Invoice": ["536367", "536368"],
            "StockCode": ["21730", "POST"],
            "Quantity": [3, 1],
            "Price": [7.5, 18.0],
        }
    )
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df1.to_excel(writer, sheet_name="Year 2009-2010", index=False)
        df2.to_excel(writer, sheet_name="Year 2010-2011", index=False)

    client = TestClient(app)
    with patch("backend.agents.analyst.invoke_structured_llm", side_effect=RuntimeError("offline")):
        resp = client.post(
            "/api/datasets/upload",
            files={
                "file": (
                    "retail_two_sheets.xlsx",
                    buf.getvalue(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
    assert resp.status_code == 200, resp.text
    prof = resp.json()["profile"]
    assert prof["row_count"] == 4
    stock_col = next(c for c in prof["columns"] if c["name"] == "StockCode")
    assert stock_col["numeric_stats"] is None
    assert not any("StockCode" in w["title"] for w in prof["warnings"])


def test_refresh_suggestions_endpoint_excludes_previous_questions(tmp_path: Path):
    csv_path = tmp_path / "orders.csv"
    pd.DataFrame(
        {
            "Invoice": ["536365", "C536366", "536367", "536368"],
            "Country": ["UK", "UK", "France", "Germany"],
            "Channel": ["Paid", "Organic", "Paid", "Email"],
            "CustomerID": [101, None, 102, 103],
            "OrderDate": ["2025-01-01", "2025-01-02", "2025-01-03", "2025-01-04"],
            "Quantity": [2, -1, 5, 3],
            "Price": [10.0, 10.0, 20.0, 15.0],
        }
    ).to_csv(csv_path, index=False)

    client = TestClient(app)
    with patch("backend.agents.analyst.invoke_structured_llm", side_effect=RuntimeError("offline")):
        up = client.post(
            "/api/datasets/upload",
            files={"file": ("orders.csv", csv_path.read_bytes(), "text/csv")},
        )
        assert up.status_code == 200
        sid = up.json()["session_id"]
        first_batch = up.json()["suggested_queries"]
        assert len(first_batch) >= 3

        ref = client.post(
            f"/api/datasets/{sid}/suggestions",
            json={"exclude_questions": first_batch},
        )
        assert ref.status_code == 200
        second_batch = ref.json()["suggested_queries"]
        assert len(second_batch) >= 1
        assert not set(first_batch).intersection(second_batch)

        assert client.post("/api/datasets/bad_session/suggestions", json={}).status_code == 404
