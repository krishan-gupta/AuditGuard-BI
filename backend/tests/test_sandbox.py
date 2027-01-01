"""Security & execution tests for the AST-hardened Python sandbox."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from backend.pipeline.sandbox import execute_in_sandbox, validate_code_ast


@pytest.fixture
def sample_csv(tmp_path: Path) -> Path:
    df = pd.DataFrame(
        {
            "country": ["UK", "UK", "Germany", "Germany", "France"],
            "revenue": [100.0, 200.0, 150.0, 250.0, 300.0],
        }
    )
    csv_file = tmp_path / "sample.csv"
    df.to_csv(csv_file, index=False)
    return csv_file


def test_blocked_import_os():
    valid, err = validate_code_ast("import os\nresult['x'] = 1")
    assert not valid
    assert "Import" in err


def test_blocked_dunder_subclasses():
    valid, err = validate_code_ast("x = ().__class__.__base__.__subclasses__()")
    assert not valid
    assert "Dunder" in err


def test_blocked_open_builtin():
    valid, err = validate_code_ast("f = open('secret.txt', 'r')")
    assert not valid
    assert "open" in err


def test_blocked_pandas_io():
    valid, err = validate_code_ast("df.to_csv('leak.csv')")
    assert not valid
    assert "to_csv" in err


def test_infinite_loop_timeout(sample_csv: Path):
    res = execute_in_sandbox("while True:\n    pass", str(sample_csv), timeout=2)
    assert not res.success
    assert res.error_type == "TimeoutError"


def test_valid_pandas_scipy_execution(sample_csv: Path):
    code = """
grouped = df.groupby("country")["revenue"].agg(["mean", "count"]).reset_index()
stat, pval = scipy_stats.ttest_ind(
    df[df["country"] == "UK"]["revenue"],
    df[df["country"] == "Germany"]["revenue"],
    equal_var=False,
)
result["metrics"] = {"total_revenue": float(df["revenue"].sum()), "p_value": float(pval)}
result["table"] = grouped.to_dict(orient="records")
result["chart"] = {
    "type": "bar",
    "title": "Revenue by Country",
    "x_key": "country",
    "y_keys": ["mean"],
    "y_labels": {"mean": "Mean Revenue"},
    "data": grouped.to_dict(orient="records"),
}
print("Computed successfully")
"""
    res = execute_in_sandbox(code, str(sample_csv), timeout=12)
    assert res.success, res.traceback
    assert res.result["metrics"]["total_revenue"] == 1000.0
    assert len(res.result["table"]) == 3
    assert "Computed successfully" in res.stdout
