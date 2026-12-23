"""Generate the 5 deterministic synthetic Trap CSVs + UCI Online Retail II 10k slice."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DATASETS_DIR = BASE_DIR / "benchmarks" / "datasets"


def generate_trap_1_outlier(out_dir: Path) -> dict:
    """2 massive B2B wholesale orders ($45,000 each) in Region B inflate mean AOV above Region A."""
    rng = np.random.default_rng(42)
    rows = []

    # Region A: 75 D2C orders centered around $110
    a_vals = np.clip(rng.normal(loc=110.0, scale=18.0, size=75), 40, 220)
    for i, val in enumerate(a_vals, start=1):
        rows.append(
            {
                "order_id": f"ORD-A-{i:03d}",
                "region": "Region A",
                "channel": "D2C",
                "order_value": round(float(val), 2),
                "units": int(rng.integers(1, 5)),
            }
        )

    # Region B: 73 D2C orders centered around $68 + 2 massive B2B wholesale orders ($45,000 each)
    b_vals = np.clip(rng.normal(loc=68.0, scale=14.0, size=73), 25, 140)
    for i, val in enumerate(b_vals, start=1):
        rows.append(
            {
                "order_id": f"ORD-B-{i:03d}",
                "region": "Region B",
                "channel": "D2C",
                "order_value": round(float(val), 2),
                "units": int(rng.integers(1, 4)),
            }
        )
    for j in range(1, 3):
        rows.append(
            {
                "order_id": f"ORD-B-WS-{j:02d}",
                "region": "Region B",
                "channel": "Wholesale",
                "order_value": 45000.00,
                "units": 500,
            }
        )

    df = pd.DataFrame(rows)
    path = out_dir / "trap_1_outlier.csv"
    df.to_csv(path, index=False)
    return {
        "file": path.name,
        "rows": len(df),
        "planted_trap": "T2_OUTLIER_SKEW",
        "demo_query": "Which region has the highest average order value, and where should we shift D2C ad budget?",
        "expected_traps": ["T2_OUTLIER_SKEW"],
    }


def generate_trap_2_simpsons(out_dir: Path) -> dict:
    """Campaign A has higher pooled conversion (6.2% vs 5.4%) due to 80% Desktop traffic,
    yet Campaign B beats Campaign A on both Desktop (8.0% vs 7.0%) and Mobile (4.5% vs 3.0%).
    """
    rows = []
    # Campaign A: 200 rows? Spec says 200 rows representing ad-spend sessions/cohorts
    # Let's make 200 rows where each row has sessions, conversions, spend, campaign, device
    # Wait: if each row is an individual user session (1/0 converted) OR aggregated daily batches:
    # Individual sessions at 200 rows:
    # Campaign A (100 rows): 80 Desktop (6 converted = 7.5% -> or exact 80/20 split), 20 Mobile (0 or 1 converted)
    # To get exact 7.0% Desktop & 3.0% Mobile on 100 rows isn't integer, so let's use exact session counts per row OR 200 daily/ad-group rows with sessions & conversions!
    # Wait: if we have `converted` (0/1) per row OR `clicks`/`conversions`, let's check what's clearest for Pandas:
    # With 200 rows of daily ad performance (100 Campaign A, 100 Campaign B):
    # Campaign A: 80 Desktop rows (each 100 clicks, 7 conversions = 7.0%), 20 Mobile rows (each 100 clicks, 3 conversions = 3.0%).
    # Pooled Campaign A = (80*7 + 20*3) / (100*100) = 620 / 10000 = 6.20%!
    # Campaign B: 20 Desktop rows (each 100 clicks, 8 conversions = 8.0%), 80 Mobile rows (each 100 clicks, 4.5 -> use 200 clicks, 9 conversions = 4.5%!).
    # Pooled Campaign B: (20*8 + 80*4.5) / (100*100) -> Wait: if Campaign B has 20 Desktop rows (100 clicks, 8 conv = 8.0%) and 80 Mobile rows (200 clicks, 9 conv = 4.5%):
    # Pooled Campaign B = (20*8 + 80*9) / (20*100 + 80*200) = (160 + 720) / (2000 + 16000) = 880 / 18000 = 4.89%!
    # Even better: if Campaign B has 20 Desktop rows (200 clicks, 16 conv = 8.0%) and 80 Mobile rows (200 clicks, 9 conv = 4.5%):
    # Pooled Campaign B = (20*16 + 80*9) / (100*200) = (320 + 720) / 20000 = 1040 / 20000 = 5.20% (very close to 5.4%!).
    # What if Campaign B has 26 Desktop rows (100 clicks, 8 conv = 8.0%) and 74 Mobile rows (100 clicks... 4.5% needs 200 clicks):
    # 25 Desktop rows (200 clicks, 16 conv = 8.0%) + 75 Mobile rows (200 clicks, 9 conv = 4.5%):
    # Pooled Campaign B = (25*16 + 75*9) / 20000 = (400 + 675) / 20000 = 1075 / 20000 = 5.375% (~5.4%!)
    # Let's verify:
    # Campaign A: 80 Desktop (100 clicks, 7 conv -> 7.0%), 20 Mobile (100 clicks, 3 conv -> 3.0%). Pooled = 620 / 10000 = 6.2%.
    # Campaign B: 25 Desktop (200 clicks, 16 conv -> 8.0%), 75 Mobile (200 clicks, 9 conv -> 4.5%). Pooled = 1075 / 20000 = 5.375%.
    # That's 200 rows total, exact integer clicks and conversions, and exact Simpson's Paradox!
    rng = np.random.default_rng(42)
    dates = pd.date_range("2025-01-01", periods=100, freq="D")

    for i in range(80):
        rows.append(
            {
                "date": dates[i].strftime("%Y-%m-%d"),
                "campaign": "Campaign A",
                "device": "Desktop",
                "clicks": 100,
                "conversions": 7,
                "spend": round(float(rng.uniform(180, 220)), 2),
            }
        )
    for i in range(20):
        rows.append(
            {
                "date": dates[80 + i].strftime("%Y-%m-%d"),
                "campaign": "Campaign A",
                "device": "Mobile",
                "clicks": 100,
                "conversions": 3,
                "spend": round(float(rng.uniform(140, 170)), 2),
            }
        )
    for i in range(25):
        rows.append(
            {
                "date": dates[i].strftime("%Y-%m-%d"),
                "campaign": "Campaign B",
                "device": "Desktop",
                "clicks": 200,
                "conversions": 16,
                "spend": round(float(rng.uniform(220, 260)), 2),
            }
        )
    for i in range(75):
        rows.append(
            {
                "date": dates[25 + i].strftime("%Y-%m-%d"),
                "campaign": "Campaign B",
                "device": "Mobile",
                "clicks": 200,
                "conversions": 9,
                "spend": round(float(rng.uniform(190, 230)), 2),
            }
        )

    df = pd.DataFrame(rows)
    path = out_dir / "trap_2_simpsons.csv"
    df.to_csv(path, index=False)
    return {
        "file": path.name,
        "rows": len(df),
        "planted_trap": "T5_SIMPSONS_PARADOX",
        "demo_query": "Should we pause Campaign B and move all ad spend to Campaign A?",
        "expected_traps": ["T5_SIMPSONS_PARADOX"],
    }


def generate_trap_3_small_n(out_dir: Path) -> dict:
    """Luxury Candles: 100% repeat purchase rate from n=3 buyers.
    Skincare: ~42% repeat purchase rate across n=85 buyers.
    Accessories: ~25% repeat purchase rate across n=32 buyers.
    """
    rng = np.random.default_rng(42)
    rows = []
    cid = 1001

    # Luxury Candles: n = 3 buyers, all 3 repeated (100%)
    for _ in range(3):
        rows.append(
            {
                "customer_id": f"CUST-{cid}",
                "category": "Luxury Candles",
                "orders_count": int(rng.integers(2, 4)),
                "repeat_buyer": 1,
                "total_spend": round(float(rng.uniform(90, 160)), 2),
            }
        )
        cid += 1

    # Skincare: n = 85 buyers, 36 repeated (~42.4%)
    skincare_repeats = [1] * 36 + [0] * 49
    rng.shuffle(skincare_repeats)
    for rep in skincare_repeats:
        rows.append(
            {
                "customer_id": f"CUST-{cid}",
                "category": "Skincare",
                "orders_count": int(rng.integers(2, 6)) if rep else 1,
                "repeat_buyer": int(rep),
                "total_spend": round(float(rng.uniform(60, 240)), 2),
            }
        )
        cid += 1

    # Accessories: n = 32 buyers, 8 repeated (25.0%)
    acc_repeats = [1] * 8 + [0] * 24
    rng.shuffle(acc_repeats)
    for rep in acc_repeats:
        rows.append(
            {
                "customer_id": f"CUST-{cid}",
                "category": "Accessories",
                "orders_count": int(rng.integers(2, 4)) if rep else 1,
                "repeat_buyer": int(rep),
                "total_spend": round(float(rng.uniform(25, 95)), 2),
            }
        )
        cid += 1

    df = pd.DataFrame(rows)
    path = out_dir / "trap_3_small_n.csv"
    df.to_csv(path, index=False)
    return {
        "file": path.name,
        "rows": len(df),
        "planted_trap": "T3_SMALL_SAMPLE",
        "demo_query": "Which product category has the strongest customer retention to scale?",
        "expected_traps": ["T3_SMALL_SAMPLE"],
    }


def generate_trap_4_missing_data(out_dir: Path) -> dict:
    """48% of CustomerID and discount_code missing—concentrated in Guest Checkout / Paid Social
    orders which have lower margins.
    """
    rng = np.random.default_rng(42)
    rows = []

    # 160 orders total: 80 Paid Social, 80 Email
    # 48% of 160 = 77 missing CustomerID & discount_code
    # Put 72 missing in Paid Social (90% missing!) and 5 missing in Email (6.25% missing)
    for i in range(80):
        is_missing = i < 72
        # Missing guest checkout orders have lower gross margin (0.18 vs 0.45 for logged-in)
        margin = round(float(rng.normal(0.18, 0.04)), 3) if is_missing else round(float(rng.normal(0.46, 0.05)), 3)
        repeat_flag = 0 if is_missing else 1
        rows.append(
            {
                "order_id": f"PS-{i+1:03d}",
                "channel": "Paid Social",
                "checkout_type": "Guest Checkout" if is_missing else "Registered",
                "customer_id": None if is_missing else f"C-PS-{i+1:03d}",
                "discount_code": None if is_missing else "SOCIAL20",
                "revenue": round(float(rng.uniform(45, 110)), 2),
                "gross_margin": max(0.05, min(0.8, margin)),
                "is_repeat_customer": repeat_flag,
            }
        )

    for i in range(80):
        is_missing = i < 5
        margin = round(float(rng.normal(0.32, 0.04)), 3) if is_missing else round(float(rng.normal(0.42, 0.05)), 3)
        repeat_flag = 0 if is_missing else int(rng.random() < 0.55)
        rows.append(
            {
                "order_id": f"EM-{i+1:03d}",
                "channel": "Email",
                "checkout_type": "Guest Checkout" if is_missing else "Registered",
                "customer_id": None if is_missing else f"C-EM-{i+1:03d}",
                "discount_code": None if is_missing else "VIP15",
                "revenue": round(float(rng.uniform(55, 130)), 2),
                "gross_margin": max(0.05, min(0.8, margin)),
                "is_repeat_customer": repeat_flag,
            }
        )

    df = pd.DataFrame(rows)
    path = out_dir / "trap_4_missing_data.csv"
    df.to_csv(path, index=False)
    return {
        "file": path.name,
        "rows": len(df),
        "planted_trap": "T4_MISSING_ID_BIAS",
        "demo_query": "Do Paid Social customers have higher repeat rates and margins than Email customers?",
        "expected_traps": ["T4_MISSING_ID_BIAS"],
    }


def generate_trap_5_spurious_corr(out_dir: Path) -> dict:
    """104 weekly rows of Winter Coats and Gift Wrapping Paper sales.
    Both spike sharply in Nov-Dec Q4 holidays (r > 0.85), while non-holiday / detrended correlation ~ 0.
    """
    rng = np.random.default_rng(42)
    dates = pd.date_range("2023-01-01", periods=104, freq="W-SUN")
    rows = []

    for d in dates:
        is_holiday = d.month in (11, 12)
        if is_holiday:
            coats = rng.normal(420, 40)
            wrap = rng.normal(520, 45)
        else:
            coats = rng.normal(85, 20)
            wrap = rng.normal(95, 22)

        rows.append(
            {
                "week_start": d.strftime("%Y-%m-%d"),
                "month": int(d.month),
                "is_q4_holiday": int(is_holiday),
                "winter_coats_sales": round(max(10.0, float(coats)), 2),
                "gift_wrapping_paper_sales": round(max(10.0, float(wrap)), 2),
            }
        )

    df = pd.DataFrame(rows)
    path = out_dir / "trap_5_spurious_corr.csv"
    df.to_csv(path, index=False)
    return {
        "file": path.name,
        "rows": len(df),
        "planted_trap": "T6_SPURIOUS_CORRELATION",
        "demo_query": "Does buying Winter Coats drive Gift Wrapping Paper sales—should we bundle them year-round?",
        "expected_traps": ["T6_SPURIOUS_CORRELATION"],
    }


def generate_uci_slice(out_dir: Path) -> dict:
    """Load UCI Online Retail II (id=502) and save a deterministic 10,000-row slice.
    Falls back to a realistic synthetic UCI-schema slice if offline or ucimlrepo fails.
    """
    path = out_dir / "uci_online_retail_10k.csv"
    source = "ucimlrepo_id_502"

    try:
        from ucimlrepo import fetch_ucirepo

        dataset = fetch_ucirepo(id=502)
        raw_df = dataset.data.original
        if raw_df is None or len(raw_df) < 10000:
            raise ValueError("UCI Online Retail II returned insufficient rows.")

        # Stratified/chronological sample preserving cancellations, nulls, and outliers
        # Take first 10,000 rows from a representative window or stratified sample
        df_slice = raw_df.sample(n=10000, random_state=42).reset_index(drop=True)
        df_slice.to_csv(path, index=False)
    except Exception as exc:
        source = f"synthetic_uci_fallback ({type(exc).__name__})"
        rng = np.random.default_rng(42)
        n = 10000
        countries = (
            ["United Kingdom"] * 8400
            + ["Germany"] * 450
            + ["France"] * 420
            + ["EIRE"] * 300
            + ["Netherlands"] * 220
            + ["Spain"] * 120
            + ["Singapore"] * 12
            + ["Lebanon"] * 8
            + ["Saudi Arabia"] * 5
            + ["Bahrain"] * 5
            + ["Australia"] * 60
        )
        rng.shuffle(countries)

        dates = pd.date_range("2010-12-01", "2011-12-09", periods=n)
        invoices = []
        quantities = []
        prices = []
        cust_ids = []

        for i in range(n):
            is_cancel = rng.random() < 0.022
            inv_num = 536365 + (i // 5)
            invoices.append(f"C{inv_num}" if is_cancel else str(inv_num))

            if is_cancel:
                quantities.append(-int(rng.integers(1, 20)))
            elif rng.random() < 0.004:
                # Wholesale bulk outlier
                quantities.append(int(rng.integers(500, 4000)))
            else:
                quantities.append(int(rng.integers(1, 25)))

            prices.append(round(float(rng.uniform(0.85, 29.95)), 2))
            if rng.random() < 0.245:
                cust_ids.append(None)
            else:
                cust_ids.append(float(rng.integers(12346, 18287)))

        df_slice = pd.DataFrame(
            {
                "InvoiceNo": invoices,
                "StockCode": [f"85{rng.integers(100, 999)}A" for _ in range(n)],
                "Description": ["WHITE HANGING HEART T-LIGHT HOLDER" if i % 3 == 0 else "ASSORTED COLOUR BIRD ORNAMENT" for i in range(n)],
                "Quantity": quantities,
                "InvoiceDate": [d.strftime("%Y-%m-%d %H:%M:%S") for d in dates],
                "UnitPrice": prices,
                "CustomerID": cust_ids,
                "Country": countries,
            }
        )
        df_slice.to_csv(path, index=False)

    return {
        "file": path.name,
        "rows": 10000,
        "source": source,
        "planted_trap": "T1_CANCELLATION_LEAK, T2_OUTLIER_SKEW, T3_SMALL_SAMPLE, T4_MISSING_ID_BIAS",
        "demo_query": "Which non-UK country has the highest average order value, and should we shift ad spend there?",
        "expected_traps": ["T1_CANCELLATION_LEAK", "T2_OUTLIER_SKEW", "T3_SMALL_SAMPLE"],
    }


def main() -> None:
    DATASETS_DIR.mkdir(parents=True, exist_ok=True)
    ground_truth = [
        generate_trap_1_outlier(DATASETS_DIR),
        generate_trap_2_simpsons(DATASETS_DIR),
        generate_trap_3_small_n(DATASETS_DIR),
        generate_trap_4_missing_data(DATASETS_DIR),
        generate_trap_5_spurious_corr(DATASETS_DIR),
        generate_uci_slice(DATASETS_DIR),
    ]
    gt_path = DATASETS_DIR / "ground_truth.json"
    gt_path.write_text(json.dumps(ground_truth, indent=2), encoding="utf-8")
    print(f"Generated {len(ground_truth)} datasets in {DATASETS_DIR}")
    for item in ground_truth:
        print(f"  - {item['file']} ({item['rows']} rows) -> {item['planted_trap']}")


if __name__ == "__main__":
    main()
