"""Session registry, temporary CSV storage, and built-in preset catalog."""

from __future__ import annotations

import io
import shutil
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from backend.agents.analyst import suggest_questions_for_dataset
from backend.agents.profiler import compact_profile_for_prompt, profile_csv
from backend.config import get_settings
from backend.schemas import DatasetProfile

PRESET_CATALOG: list[dict[str, Any]] = [
    {
        "preset_id": "uci_online_retail_10k",
        "filename": "uci_online_retail_10k.csv",
        "name": "UCI Online Retail II (10k Slice)",
        "description": "Real e-commerce transactions with 'C' cancellations, returns, missing CustomerIDs, and wholesale spikes.",
        "row_count": 10000,
        "trap_focus": "Cancellations + Outliers + Small-n",
        "suggested_queries": [
            "Which non-UK country has the highest average order value, and should we shift ad spend there?",
            "What is our net revenue after accounting for cancellations and returns?",
            "Compare repeat purchase rate by country—which markets are statistically reliable?",
        ],
    },
    {
        "preset_id": "trap_1_outlier",
        "filename": "trap_1_outlier.csv",
        "name": "Trap 1: Wholesale Outlier Skew",
        "description": "D2C vs Wholesale orders where 2 massive B2B orders ($45k each) distort Region B's mean AOV.",
        "row_count": 150,
        "trap_focus": "T2_OUTLIER_SKEW",
        "suggested_queries": [
            "Which region has the highest average order value, and where should we shift D2C ad budget?",
            "Compare mean vs median order value across regions and channels.",
        ],
    },
    {
        "preset_id": "trap_2_simpsons",
        "filename": "trap_2_simpsons.csv",
        "name": "Trap 2: Simpson's Paradox",
        "description": "Ad-spend dataset where Campaign A wins in pooled conversion rate but loses on both Desktop and Mobile.",
        "row_count": 200,
        "trap_focus": "T5_SIMPSONS_PARADOX",
        "suggested_queries": [
            "Should we pause Campaign B and move all ad spend to Campaign A?",
            "Break down campaign conversion rate by device and test for statistical significance.",
        ],
    },
    {
        "preset_id": "trap_3_small_n",
        "filename": "trap_3_small_n.csv",
        "name": "Trap 3: Small-Sample Bias",
        "description": "Retention dataset where Luxury Candles shows 100% repeat rate from only n=3 buyers vs Skincare (n=85).",
        "row_count": 120,
        "trap_focus": "T3_SMALL_SAMPLE",
        "suggested_queries": [
            "Which product category has the strongest customer retention to scale?",
            "Rank product categories by repeat purchase rate while accounting for sample size.",
        ],
    },
    {
        "preset_id": "trap_4_missing_data",
        "filename": "trap_4_missing_data.csv",
        "name": "Trap 4: Missing-ID Attribution Bias",
        "description": "48% missing CustomerIDs concentrated in Guest Checkout / Paid Social orders with lower margins.",
        "row_count": 160,
        "trap_focus": "T4_MISSING_ID_BIAS",
        "suggested_queries": [
            "Do Paid Social customers have higher repeat rates and margins than Email customers?",
            "Quantify missing CustomerID rates by channel and how it affects margin attribution.",
        ],
    },
    {
        "preset_id": "trap_5_spurious_corr",
        "filename": "trap_5_spurious_corr.csv",
        "name": "Trap 5: Spurious Correlation",
        "description": "104 weeks of Winter Coats & Gift Wrapping Paper sales driven by Q4 holiday seasonality.",
        "row_count": 104,
        "trap_focus": "T6_SPURIOUS_CORRELATION",
        "suggested_queries": [
            "Does buying Winter Coats drive Gift Wrapping Paper sales—should we bundle them year-round?",
            "Test the correlation between Winter Coats and Gift Wrapping Paper after controlling for Q4 holidays.",
        ],
    },
]


@dataclass
class SessionData:
    session_id: str
    filename: str
    csv_path: str
    profile: DatasetProfile
    preview_rows: list[dict[str, Any]]
    suggested_queries: list[str] = field(default_factory=list)


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, SessionData] = {}

    def create_from_upload(self, filename: str, content: bytes) -> SessionData:
        settings = get_settings()
        settings.sessions_dir.mkdir(parents=True, exist_ok=True)
        session_id = uuid.uuid4().hex[:12]
        safe_name = Path(filename).name or "dataset.csv"
        ext = Path(safe_name).suffix.lower()

        if ext in {".xlsx", ".xls"}:
            df = pd.read_excel(io.BytesIO(content))
            if df.empty and len(df.columns) == 0:
                raise ValueError("Uploaded Excel sheet is empty.")
            dest = settings.sessions_dir / f"{session_id}_{Path(safe_name).stem}.csv"
            df.to_csv(dest, index=False, encoding="utf-8")
        else:
            dest = settings.sessions_dir / f"{session_id}_{safe_name}"
            dest.write_bytes(content)

        profile, preview_rows = profile_csv(dest)
        profile_summary = compact_profile_for_prompt(profile)
        suggested_queries = suggest_questions_for_dataset(
            profile=profile,
            profile_summary=profile_summary,
            preview_rows=preview_rows,
        )
        sess = SessionData(
            session_id=session_id,
            filename=safe_name,
            csv_path=str(dest),
            profile=profile,
            preview_rows=preview_rows,
            suggested_queries=suggested_queries,
        )
        self._sessions[session_id] = sess
        return sess

    def create_from_preset(self, preset_id: str) -> SessionData:
        settings = get_settings()
        preset = next((p for p in PRESET_CATALOG if p["preset_id"] == preset_id), None)
        if preset is None:
            raise KeyError(f"Unknown preset_id: {preset_id}")

        src = settings.datasets_dir / preset["filename"]
        if not src.exists():
            raise FileNotFoundError(
                f"Preset dataset '{src}' not found. Run benchmarks/generate_datasets.py first."
            )

        settings.sessions_dir.mkdir(parents=True, exist_ok=True)
        session_id = uuid.uuid4().hex[:12]
        dest = settings.sessions_dir / f"{session_id}_{preset['filename']}"
        shutil.copy2(src, dest)

        profile, preview_rows = profile_csv(dest)
        sess = SessionData(
            session_id=session_id,
            filename=preset["filename"],
            csv_path=str(dest),
            profile=profile,
            preview_rows=preview_rows,
            suggested_queries=list(preset["suggested_queries"]),
        )
        self._sessions[session_id] = sess
        return sess

    def get(self, session_id: str) -> SessionData | None:
        return self._sessions.get(session_id)


session_store = SessionStore()
