# Autonomous BI Guardrail

**A 3-Agent Self-Verifying E-Commerce & Ad-Spend Auditor**

Autonomous BI Guardrail prevents silent statistical, data-hygiene, and causal-reasoning errors in AI-generated analytics. Instead of blindly running a single LLM-generated Pandas script, every query goes through deterministic profiling, an AST-hardened Python sandbox, and an adversarial 6-Trap Critic before results reach the user.

---

## Architecture

```mermaid
flowchart TD
    START([CSV Upload / Preset]) --> P[Agent 1: Deterministic Profiler]
    P --> A[Agent 2: Growth & Revenue Analyst]
    A --> S[AST-Hardened Sandbox - 5s Timeout]
    S -- "Traceback & retries < 2" --> A
    S -- "Success" --> I[Agent 2: Insight Synthesis]
    I --> C[Agent 3: 6-Trap Statistical Critic]
    C -- "REJECT & cycles < 3" --> A
    C -- "APPROVE" --> F[Verified Report + Before/After Diff]
```

### The 6 Statistical & Business-Logic Traps Audited
1. **`T1_CANCELLATION_LEAK`** — `'C'`-prefixed cancellation invoices & negative/zero quantity returns.
2. **`T2_OUTLIER_SKEW`** — Bulk/wholesale outliers inflating `mean()` over `median()`.
3. **`T3_SMALL_SAMPLE`** — Segments with `n < 30` producing misleading 0% or 100% rates.
4. **`T4_MISSING_ID_BIAS`** — `>20%` missing `CustomerID` / attribution columns concentrated in one channel.
5. **`T5_SIMPSONS_PARADOX`** — Pooled campaign/channel averages reversing when stratified by confounders (e.g., `device`).
6. **`T6_SPURIOUS_CORRELATION`** — Cross-SKU correlations driven by Q4 holiday seasonality rather than true lift.

---

## Quick Start

### 1. Backend Setup
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r backend/requirements.txt
copy .env.example .env
# Edit .env and set your LLM_API_KEY (OpenRouter, Groq, Gemini, or OpenAI)
```

Generate the 5 synthetic Trap CSVs + UCI Online Retail II 10k slice:
```powershell
python benchmarks/generate_datasets.py
```

Start the FastAPI backend:
```powershell
uvicorn backend.main:app --reload --port 8000
```

### 2. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## Testing & Benchmarking

Run the unit & integration test suite:
```powershell
python -m pytest backend/tests/ -v
```

Run the Baseline vs. 3-Agent Guardrail benchmark (`benchmarks/evaluate.py`):
```powershell
python benchmarks/evaluate.py
```
Outputs `eval_results.json`, `eval_summary.csv`, and `comparison_chart.png` to `benchmarks/results/`.
