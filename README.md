# Autonomous BI Guardrail

**A 3-Agent Self-Verifying E-Commerce & Ad-Spend Auditor**

Autonomous BI Guardrail eliminates silent statistical, data-hygiene, and causal-reasoning errors in AI-generated business analytics. Instead of trusting a single unverified LLM-generated Python script, every user question passes through deterministic schema and anomaly profiling, an AST-hardened Python execution sandbox, and an adversarial **6-Trap Statistical Critic** before insights reach the dashboard or exported reports.

---

## Key Capabilities

- **3-Agent Self-Verifying Pipeline (LangGraph)**:
  - **Agent 1 — Deterministic Profiler**: Streams uploaded `.csv`, `.xlsx`, and `.xls` files (up to `100 MB` via Rust-backed `python-calamine` with `openpyxl`/`xlrd` fallbacks and automatic multi-sheet concatenation for matching schemas) and runs exact Pandas/SciPy checks to flag cancellations, outlier skew, small samples, missing-ID bias, Simpson's Paradox confounders, seasonality spans, and corrupted non-numeric strings—while protecting identifier/SKU columns (e.g., `StockCode`, `CustomerID`, `Invoice`) from false numeric-corruption or outlier alerts.
  - **Agent 2 — Growth & Revenue Analyst**: Generates Python (`pandas`, `numpy`, `scipy`) analysis code, repairs execution tracebacks using exact failing `<sandbox>` line hints, handles out-of-scope questions cleanly, and synthesizes executive insights, charts, tables, and recommended actions strictly grounded in sandbox outputs.
  - **Agent 3 — Adversarial 6-Trap Statistical Critic**: Audits both the executed Python code and the drafted findings against six recurring BI pitfalls (including Gross vs. Net accounting sign hygiene and overlapping cancellation/return deduplication), rejecting flawed analyses until statistical rigor passes or flagging explicit caveats on exhaustion.
- **Diverse Suggested Questions + On-Demand Refresh**: Profiles uploaded datasets to generate 4 distinct starter questions spanning revenue drivers, customer behavior, time-series trends, and trap audits, with a **More ideas** button (`POST /api/datasets/{session_id}/suggestions`) to fetch fresh non-repeating questions anytime.
- **Real-Time SSE Live Trace & Instant Stop**: Streams step-by-step agent execution events, latency (`s`), token usage, drafted Python code, and critic verdicts via Server-Sent Events (`/api/analyze/stream`), with cooperative cancellation via **Stop** (`/api/analyze/stop/{session_id}`).
- **Side-by-Side Baseline Comparison & Verification Diff**: Compares a **Naive Single-Prompt LLM** directly against the **3-Agent Guardrail**—including triggering the baseline on demand (`/api/analyze/baseline`) even if **Compare vs. Naive LLM** is toggled mid-run or post-run—alongside a **Before vs. After Verification Diff** with formatted metric deltas (`delta`, `VERIFIED`, and `DRAFT #1` badges).
- **Interactive Analytics Workspace**: Includes dynamic Recharts charts (`bar`, `grouped_bar`, `line`, `scatter`), computed summary tables, statistical test results (`stat`, `p_value`), schema/data preview modal, and dedicated status views for **Out-of-Scope** queries and **Execution Diagnostics** (never exposing raw tracebacks under a verified badge).
- **Executive PDF & Markdown Export**:
  - **PDF Audit Report (`/api/export/pdf`)**: Corporate-styled PDF (`fpdf2` + `matplotlib`) featuring status badges, executive answer & action cards, embedded bar/line/scatter charts with data labels, wrapped Agent 1 health warnings, green Agent 3 verified-check pills, proportional Helvetica tables with right-aligned numeric columns, statistical test logs, and compact 1-page Scope Assessments for out-of-scope queries.
  - **Markdown Audit Report (`/api/export/markdown`)**: Portable Markdown report containing warnings, caught traps, executive summary, and the final verified Python script.
- **Built-in Trap & UCI Retail Presets**: Includes 5 targeted statistical-trap datasets plus a 10,000-row slice of UCI Online Retail II for instant interactive testing.

---

## Architecture

```mermaid
flowchart TD
    START([CSV / Excel Upload or Preset]) --> P[Agent 1: Deterministic Profiler]
    P --> Q[Tailored Question Suggestions]
    P --> A[Agent 2: Analyst Code Gen]
    A --> S[AST-Hardened Sandbox - 5s Timeout]
    S -- "Traceback & exec retries < 2" --> A
    S -- "Execution OK" --> I[Agent 2: Insight Synthesis]
    I --> C[Agent 3: 6-Trap Statistical Critic]
    C -- "REJECT & critic cycles < 3" --> A
    C -- "APPROVE or Max Cycles" --> F[Verified Report + Before/After Diff + PDF/MD Export]
```

### Retry Budgets & Cancellation
- **Execution Self-Repair**: Up to `MAX_EXECUTION_RETRIES` (`2` by default) automatic Analyst code-repair loops if the sandbox raises a Python exception or timeout.
- **Critic Revision Cycles**: Up to `MAX_CRITIC_RETRIES` (`3` by default) adversarial Analyst–Critic revision loops when statistical or business-logic traps are triggered.
- **Cooperative Cancellation**: Both client disconnect and `POST /api/analyze/stop/{session_id}` cancel active runs cleanly across streaming iterations.

---

## The 6 Statistical & Business-Logic Traps Audited

| Trap Code | Name | What It Catches |
|---|---|---|
| `T1_CANCELLATION_LEAK` | Cancellation & Return Leak | `'C'`-prefixed cancellation invoices, negative quantities, zero-quantity rows, corrupted non-numeric strings, double-counted overlapping rows, and Gross vs. Net revenue sign inversions (`net > gross`). |
| `T2_OUTLIER_SKEW` | Outlier & Mean/Median Skew | Bulk/wholesale outliers distorting `mean()` relative to `median()`, requiring IQR/percentile checks and mean-vs-median reporting. |
| `T3_SMALL_SAMPLE` | Small-Sample Variance | Segments with `n < 30` producing misleading `0%` or `100%` rates without confidence intervals (e.g., Wilson score lower bound) or sample-size caveats. |
| `T4_MISSING_ID_BIAS` | Missing-ID Attribution Bias | `>20%` missing `CustomerID` / attribution identifiers concentrated in specific channels (e.g., guest checkout / paid social) skewing repeat-rate or margin attribution. |
| `T5_SIMPSONS_PARADOX` | Simpson's Paradox | Pooled campaign or channel averages that reverse direction when stratified by confounding dimensions such as `device` or `region`. |
| `T6_SPURIOUS_CORRELATION` | Spurious Time-Series Correlation | Cross-SKU correlations driven by shared Q4/holiday seasonality rather than causal lift. |

---

## Security & Sandbox Design

Generated Python scripts execute inside `backend/pipeline/sandbox.py` under strict static and runtime controls:
- **AST Validation**: Blocks `import` / `from ... import` (`ast.Import`, `ast.ImportFrom`), `global`, and `nonlocal` statements, while safely mapping pre-approved analytical imports (`pandas`, `numpy`, `scipy`, `math`, `datetime`, `re`, `statistics`, etc.) into injected globals.
- **Blocked Builtins & Modules**: Denies `open`, `exec`, `eval`, `compile`, `__import__`, `getattr`/`setattr`/`delattr`, `os`, `sys`, `subprocess`, `shutil`, `pathlib`, `socket`, `requests`, `urllib`, `pickle`, and interactive/debugger helpers.
- **Blocked Pandas I/O**: Blocks arbitrary disk/SQL/network serialization methods (`to_csv`, `to_excel`, `read_csv`, `read_sql`, `to_pickle`, `read_parquet`, etc.).
- **Process Isolation, Timeout Scaling & Diagnostics**: Runs code in a fresh `multiprocessing` `spawn` subprocess reading only the session's target CSV, enforcing `SANDBOX_TIMEOUT_SECONDS` (default `5s`, automatically scaling to `30s` / `45s` / `60s` for `>10 MB` / `>30 MB` / `>60 MB` datasets) and annotating exceptions with the exact failing `<sandbox>` source line for reliable self-repair.

---

## Project Structure

```text
.
├── .env.example                     # Environment variable template (secrets in .env are gitignored)
├── .gitignore
├── README.md
├── start_app.bat                    # Windows one-click launcher (datasets + backend + frontend + browser)
├── docs/
│   └── technical_specification.md   # Master architecture & 6-trap design specification
├── data/
│   └── samples/                     # Standalone sample CSVs for manual upload testing
│       ├── sales_data_with_marketing_intervention.csv
│       └── superstore.csv
├── backend/
│   ├── __init__.py
│   ├── main.py                      # FastAPI REST & SSE server (uvicorn backend.main:app)
│   ├── requirements.txt             # Python dependencies
│   ├── core/
│   │   ├── config.py                # Provider URLs, model names, retry & sandbox limits
│   │   ├── llm_client.py            # OpenAI-compatible LLM wrapper (OpenRouter, Groq, Gemini, OpenAI)
│   │   ├── schemas.py               # Pydantic models for requests, profiles, warnings, reports
│   │   └── session_store.py         # Streamed CSV/XLSX/XLS parsing (calamine + multi-sheet), sessions, & presets
│   ├── agents/
│   │   ├── profiler.py              # Agent 1: Deterministic profiler, ID protection, & corruption checks
│   │   ├── analyst.py               # Agent 2: Code gen, insight synthesis, & question suggestions
│   │   └── critic.py                # Agent 3: Adversarial 6-Trap statistical & logic auditor
│   ├── pipeline/
│   │   ├── graph.py                 # LangGraph orchestration, out-of-scope routing, & run cancellation
│   │   ├── sandbox.py               # AST-hardened Python sandbox with spawn isolation & scaled timeouts
│   │   ├── baseline.py              # Naive Single-Prompt LLM pipeline for side-by-side comparison
│   │   └── pdf_report.py            # Corporate-styled PDF report generator (fpdf2 + matplotlib)
│   └── tests/
│       ├── conftest.py              # Isolates session temp files during pytest runs
│       ├── test_graph.py            # Graph self-repair, critic reject->approve, retry termination tests
│       ├── test_profiler.py         # Trap detection, ID protection, multi-sheet Excel, & suggestions tests
│       ├── test_resilience.py       # Fence stripping, boundary corruption, baseline API & PDF tests
│       └── test_sandbox.py          # Security isolation, blocked I/O, timeout & scipy/pandas tests
├── benchmarks/
│   ├── generate_datasets.py         # Generates the 5 trap CSVs + UCI Online Retail II 10k slice
│   ├── evaluate.py                  # Runs Baseline vs. 3-Agent Guardrail benchmark harness
│   ├── uci_queries.json             # 20 benchmark analytical queries for UCI Online Retail II
│   ├── datasets/                    # Generated CSVs & ground_truth.json
│   └── results/                     # Output eval_results.json, eval_summary.csv, comparison_chart.png
└── frontend/
    ├── package.json                 # React 19, Vite 8, Tailwind CSS v4, Recharts, Lucide, oxlint
    └── src/
        ├── App.tsx                  # Main application shell & SSE orchestration
        ├── components/
        │   ├── layout/
        │   │   └── HeaderBar.tsx    # Provider status, Baseline toggle, Export .md / Export .pdf
        │   ├── dataset/
        │   │   ├── DatasetPanel.tsx # CSV/Excel drag-and-drop upload, presets, & Agent 1 health pills
        │   │   └── DataPreviewModal.tsx # Schema & sample rows modal
        │   ├── workspace/
        │   │   ├── WorkspacePanel.tsx # Query bar, refreshable suggestions, charts/tables/tests, insights
        │   │   ├── ChartRenderer.tsx  # Recharts bar / grouped_bar / line / scatter renderer
        │   │   ├── BaselineCompare.tsx # Side-by-side Naive LLM vs. Guardrail comparison cards
        │   │   └── VerificationDiff.tsx # Before vs. After Critic catch with formatted metric deltas
        │   ├── trace/
        │   │   └── AgentTracePanel.tsx # Live SSE step trace with latency, tokens, & payloads
        │   └── common/
        │       └── FormattedText.tsx # Inline markdown bold/code formatting renderer
        ├── services/api.ts          # REST & SSE streaming client
        ├── types/api.ts             # TypeScript API contracts
        └── utils/format.ts          # Latency (`s`), metric value formatting, & bullet helpers
```

---

## Quick Start

### Option A: One-Click Launch (Windows)
Once Python `.venv` and `frontend/node_modules` are installed and `.env` is configured, double-click or run:
```bat
start_app.bat
```
This script verifies `.venv`, generates benchmark/demo datasets if missing, starts the FastAPI backend on `http://127.0.0.1:8000`, starts the Vite React frontend on `http://localhost:5173`, polls `/api/health`, and opens the browser automatically.

### Option B: Manual Setup

#### 1. Backend Setup
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install -r backend/requirements.txt
copy .env.example .env
```
Edit `.env` and set your `LLM_API_KEY` (never commit `.env`—it is ignored by `.gitignore`).

Generate the 5 synthetic Trap CSVs and the UCI Online Retail II 10k slice:
```powershell
.\.venv\Scripts\python.exe benchmarks/generate_datasets.py
```

Start the FastAPI backend:
```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

#### 2. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173` in your browser.

---

## Environment Configuration (`.env`)

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `openrouter` | Provider preset: `openrouter`, `groq`, `gemini`, or `openai`. |
| `LLM_API_KEY` | *(required)* | API key for your chosen OpenAI-compatible provider. |
| `LLM_BASE_URL` | `https://openrouter.ai/api/v1` | Optional override for custom OpenAI-compatible endpoints. |
| `ANALYST_MODEL` | `google/gemini-2.5-flash` | Model used by Agent 2 (code generation & insight synthesis). |
| `CRITIC_MODEL` | `google/gemini-2.5-flash` | Model used by Agent 3 (6-Trap statistical audit). |
| `BASELINE_MODEL` | `google/gemini-2.5-flash` | Model used for the unguarded Naive LLM comparison. |
| `SANDBOX_TIMEOUT_SECONDS` | `5` | Subprocess wall-clock timeout per sandbox execution. |
| `MAX_EXECUTION_RETRIES` | `2` | Maximum Analyst code-repair retries after sandbox errors. |
| `MAX_CRITIC_RETRIES` | `3` | Maximum Analyst–Critic revision loops on trap rejection. |
| `MAX_UPLOAD_MB` | `100` | Maximum dataset upload size in megabytes (`.csv`, `.xlsx`, `.xls`). |
| `CORS_ORIGINS` | `http://localhost:5173` | Comma-separated allowed frontend origins. |

---

## API Reference

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Returns backend status, active provider/models, API key flag, and `max_upload_mb`. |
| `GET` | `/api/presets` | Lists the 6 built-in demo datasets with descriptions and suggested audit queries. |
| `POST` | `/api/datasets/upload` | Streams and profiles a `.csv`, `.xlsx`, or `.xls` file (up to 100 MB, multi-sheet aware), returning `session_id`, `profile`, `preview_rows`, and `suggested_queries`. |
| `POST` | `/api/datasets/preset/{preset_id}` | Initializes an analysis session from a built-in preset dataset. |
| `GET` | `/api/datasets/{session_id}/preview` | Returns column metadata and sample rows for the active session. |
| `POST` | `/api/datasets/{session_id}/suggestions` | Generates 4 fresh, non-repeating suggested questions excluding previously shown queries. |
| `POST` | `/api/analyze/stream` | Streams SSE events (`trace_step`, `baseline_result`, `final_result`, `done`) for a query. |
| `POST` | `/api/analyze/baseline` | Runs the Naive Single-Prompt LLM baseline on demand (including mid-run or post-run toggle). |
| `POST` | `/api/analyze/stop/{session_id}` | Cooperatively cancels an active streaming analysis run for `session_id`. |
| `POST` | `/api/export/markdown` | Exports the verified audit findings and final Python script as a `.md` download. |
| `POST` | `/api/export/pdf` | Generates and downloads a formatted executive `.pdf` audit report with embedded charts. |

---

## Built-in Demo Presets

1. **`uci_online_retail_10k`** — Real e-commerce transactions containing `'C'` cancellations, returns, missing `CustomerID` values, and wholesale spikes (`10,000` rows).
2. **`trap_1_outlier`** — D2C vs. Wholesale orders where two `$45k` B2B orders distort Region B's mean AOV (`150` rows, `T2_OUTLIER_SKEW`).
3. **`trap_2_simpsons`** — Ad-spend data where Campaign A wins in pooled conversion rate but loses on both Desktop and Mobile (`200` rows, `T5_SIMPSONS_PARADOX`).
4. **`trap_3_small_n`** — Retention dataset where Luxury Candles shows a `100%` repeat rate from only `n=3` buyers vs. Skincare `n=85` (`120` rows, `T3_SMALL_SAMPLE`).
5. **`trap_4_missing_data`** — `48%` missing `CustomerID`s concentrated in Guest Checkout / Paid Social orders with lower margins (`160` rows, `T4_MISSING_ID_BIAS`).
6. **`trap_5_spurious_corr`** — `104` weeks of Winter Coats & Gift Wrapping Paper sales driven by Q4 holiday seasonality (`104` rows, `T6_SPURIOUS_CORRELATION`).

---

## Testing & Benchmarking

### Run Backend Tests
Runs the `21` unit & integration tests across `test_graph.py`, `test_profiler.py`, `test_resilience.py`, and `test_sandbox.py`:
```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/ -v
```

### Verify Frontend Build & Lint
```powershell
cd frontend
npm run build
npm run lint
```

### Run Baseline vs. 3-Agent Benchmark
Run live LLM evaluation across the trap suite and up to 20 UCI queries:
```powershell
.\.venv\Scripts\python.exe benchmarks/evaluate.py --max-uci 20
```
Or run the deterministic offline Profiler check (requires no API key):
```powershell
.\.venv\Scripts\python.exe benchmarks/evaluate.py --offline
```
Outputs `eval_results.json`, `eval_summary.csv`, and `comparison_chart.png` to `benchmarks/results/`.
