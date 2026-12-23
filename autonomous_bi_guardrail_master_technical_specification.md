# Autonomous BI Guardrail — Master Technical Specification (`PROJECT_SPEC.md`)

> **Implementation-Ready Blueprint** — Hand this document directly to an AI coding agent to scaffold, implement, test, and benchmark **Autonomous BI Guardrail: A 3-Agent Self-Verifying E-Commerce & Ad-Spend Auditor**.

---

## 1. Product Vision & Feature Scope (14 Features)

This application is a **closed-loop, stateful multi-agent Business Intelligence workbench** that prevents silent statistical errors in AI-generated analytics. Instead of blindly running one LLM-generated Pandas script, every analysis is profiled deterministically, executed inside an AST-hardened sandbox, and audited by an adversarial Critic agent against 6 domain traps before results reach the user.

### Complete Feature Matrix

| # | Layer | Feature | Concrete Deliverable |
| :--- | :--- | :--- | :--- |
| **1** | Data Engine | **Schema-Agnostic + E-Commerce Data Profiler (Agent 1)** | Deterministic Pandas profiler running on all columns (dtypes, nulls, duplicates, cardinality, IQR outliers, small segments) plus heuristic role detection for e-commerce & ad-spend columns (`InvoiceNo`/`'C'` cancels, `Quantity` returns, `CustomerID`, `UnitPrice`, `Campaign`/`Device`). |
| **2** | Execution | **AST-Hardened Python Sandbox** | Static `ast.parse()` validator blocking unsafe imports/builtins/dunders, restricted globals, and `multiprocessing` isolation (`spawn`-safe on Windows & Linux) with a 5-second timeout and output truncation. |
| **3** | Agent Loop | **Growth & Revenue Analyst (Agent 2)** | Writes constrained Pandas/SciPy code, performs hypothesis tests where relevant, outputs Recharts JSON (`bar`, `grouped_bar`, `line`, `scatter`) and a draft takeaway. |
| **4** | Agent Loop | **Separate Execution Self-Repair Loop** | Automatically captures Python tracebacks and retries code fixes (up to 2 syntax/runtime repairs) without consuming the Critic's statistical audit budget. |
| **5** | Agent Loop | **6-Trap Statistical & Business-Logic Critic (Agent 3)** | Audits code, outputs, and insights against all 6 traps (Cancellation Leak, Wholesale Outlier Skew, Small-Sample Bias, Missing-ID Attribution Bias, Simpson's Paradox, and Spurious Correlation/Seasonality), returning `APPROVE` or `REJECT` with exact Python verification instructions (up to 3 audit cycles). |
| **6** | Orchestration | **Stateful LangGraph Pipeline (`StateGraph`)** | Typed shared state with append-only trace reducer, conditional routing between sandbox repair and Critic rejection loops, and live event streaming. |
| **7** | LLM Layer | **Provider-Agnostic Model Router + Telemetry** | `.env`-configured OpenAI-compatible/LangChain client (supporting OpenRouter, Groq, Gemini, OpenAI) with independent `ANALYST_MODEL` and `CRITIC_MODEL` settings, strict Pydantic structured outputs, and per-step latency + token tracking. |
| **8** | Trust UX | **Before-vs-After Verification Diff & Badges** | Stores Draft #1 (pre-Critic) vs. Final Verified output; renders `Verified (1st Pass)`, `Revised after Critic Catch`, or `Completed with Caveats` badges with a diff toggle. |
| **9** | Demo UX | **Side-by-Side "Naive Baseline vs. Guardrail" Mode** | Toggle in the UI to run the single-prompt baseline alongside the 3-Agent Guardrail on the same query, visually demonstrating why naive LLM BI fails. |
| **10** | Demo UX | **Preset Dataset & Tricky Question Launcher** | One-click loader for the UCI Online Retail II 10k slice and all 5 synthetic Trap CSVs, each paired with 2–3 pre-written demo prompts plus free-text input. |
| **11** | Backend API | **FastAPI + Real-Time SSE Streaming** | REST endpoints for upload, presets, preview, and audit export, plus an SSE endpoint streaming every agent transition, code snippet, traceback, and Critic decision live. |
| **12** | Frontend UI | **3-Panel Dark-Mode React Workbench** | Responsive 3-column workbench (Dataset & Health Pills | Interactive Recharts & Verified Insight | Live Collapsible Agent Trace) with Data Preview modal and table/chart tabs. |
| **13** | Portability | **One-Click Markdown Audit Report Export** | Downloads a reproducible `.md` report containing dataset health warnings, traps caught, before-vs-after insight diff, and the final verified Python script. |
| **14** | Evaluation | **Synthetic Trap Suite + Automated Eval Harness** | Reproducible script generating the 5 planted Trap CSVs + UCI slice, plus `evaluate.py` benchmarking Baseline vs. 3-Agent Guardrail on Trap Catch Rate, Execution Success Rate, Latency, and Token Overhead. |

---

## 2. Technology Stack & Exact Versions

| Layer | Technology | Target Setup / Notes |
| :--- | :--- | :--- |
| **Runtime** | Python `3.11+` / Node.js `20+` | Windows & Linux compatible (ensure `multiprocessing` uses `spawn`-safe top-level worker functions). |
| **Orchestration** | `langgraph>=1.2,<2.0` | Uses `StateGraph`, `START`, `END`, `TypedDict` state with `Annotated[list, operator.add]` reducers, and `.astream()`. |
| **LLM Integration** | `langchain-openai`, `langchain-core`, `pydantic>=2.7` | Uses OpenAI-compatible base URLs (works seamlessly with OpenRouter, Groq, Gemini OpenAI endpoint, or OpenAI) + `.with_structured_output()` with JSON fallback. |
| **Data & Stats** | `pandas`, `numpy`, `scipy`, `ucimlrepo`, `matplotlib` | Deterministic profiling, statistical tests (`scipy.stats`), UCI dataset loading (`id=502`), and benchmark plots. |
| **Backend** | `fastapi`, `uvicorn[standard]`, `python-multipart`, `sse-starlette`, `python-dotenv` | Async SSE streaming via `EventSourceResponse` or native `StreamingResponse(media_type="text/event-stream")`. |
| **Frontend** | React `19` + Vite `6+` + TypeScript | Scaffolded via `npm create vite@latest frontend -- --template react-ts`. |
| **Styling** | Tailwind CSS `v4` (`tailwindcss`, `@tailwindcss/vite`) | Configured via Vite plugin (`plugins: [react(), tailwindcss()]`) and `@import "tailwindcss";` in `src/index.css` — **do not create `tailwind.config.js`**. |
| **Charts & Icons** | `recharts` (`v3.x`), `lucide-react` | Supports `BarChart`, `LineChart`, `ScatterChart`, and `ResponsiveContainer`. |

---

## 3. Repository Structure

```text
autonomous-bi-guardrail/
├── .env.example
├── PROJECT_SPEC.md
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── config.py                # Env settings, model routing, limits & paths
│   ├── llm_client.py            # Provider-agnostic LLM wrapper + token/latency meter
│   ├── schemas.py               # Pydantic models for Profiler, Analyst, Critic, ChartSpec, API
│   ├── sandbox.py               # AST validator + multiprocessing 5s-timeout executor
│   ├── graph.py                 # LangGraph StateGraph, conditional edges & runner
│   ├── baseline.py              # Single-prompt naive LLM runner (for UI compare + eval)
│   ├── session_store.py         # Session registry, temp CSV storage, preset catalog
│   ├── main.py                  # FastAPI app, REST routes & SSE streaming endpoint
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── profiler.py          # Agent 1: Generic + heuristic e-commerce/ad-spend profiler
│   │   ├── analyst.py           # Agent 2: Code gen, traceback repair & chart/insight synthesis
│   │   └── critic.py            # Agent 3: 6-trap adversarial statistical & business-logic auditor
│   └── tests/
│       ├── test_sandbox.py      # Security tests (blocked imports, dunders, infinite loop timeout)
│       ├── test_profiler.py     # Profiling tests on messy UCI & ad-spend fixtures
│       └── test_graph.py        # Mocked end-to-end loop tests (repair + reject -> approve)
├── benchmarks/
│   ├── generate_datasets.py     # Creates 5 deterministic Trap CSVs + UCI 10k slice
│   ├── datasets/                # Generated CSVs + ground_truth.json
│   ├── uci_queries.json         # 20 real business queries on UCI Online Retail II
│   ├── evaluate.py              # Baseline vs. 3-Agent benchmark runner + metrics + plots
│   └── results/                 # Output JSON/CSV tables and PNG comparison charts
└── frontend/
    ├── package.json
    ├── vite.config.ts           # React + @tailwindcss/vite + API proxy to :8000
    ├── index.html
    └── src/
        ├── main.tsx
        ├── index.css            # @import "tailwindcss"; + dark theme tokens
        ├── types/
        │   └── api.ts           # Strict TS interfaces mirroring backend schemas & SSE events
        ├── services/
        │   └── api.ts           # Upload, presets, SSE stream consumer, report export
        ├── components/
        │   ├── HeaderBar.tsx        # App branding, model badge, Compare Mode toggle
        │   ├── DatasetPanel.tsx     # Left panel: Upload, Presets, Stats, Health Pills, Preview
        │   ├── DataPreviewModal.tsx # First 15 rows + column schema table modal
        │   ├── WorkspacePanel.tsx   # Center panel: Prompt bar, Suggested queries, Diff & Charts
        │   ├── ChartRenderer.tsx    # Recharts Bar / GroupedBar / Line / Scatter + Data Table tab
        │   ├── VerificationDiff.tsx # Before vs. After Critic Catch comparison card
        │   ├── BaselineCompare.tsx  # Side-by-side Naive LLM vs. Guardrail comparison panel
        │   └── AgentTracePanel.tsx  # Right panel: Collapsible live trace cards, code & telemetry
        └── App.tsx                  # 3-panel layout & SSE state reducer
```

---

## 4. Detailed Module Specifications

### 4.1 Environment Configuration (`backend/config.py` & `.env.example`)

```ini
LLM_PROVIDER=openrouter           # openrouter | groq | gemini | openai
LLM_API_KEY=your_api_key_here
LLM_BASE_URL=https://openrouter.ai/api/v1
ANALYST_MODEL=google/gemini-2.5-flash
CRITIC_MODEL=google/gemini-2.5-flash
BASELINE_MODEL=google/gemini-2.5-flash
SANDBOX_TIMEOUT_SECONDS=5
MAX_EXECUTION_RETRIES=2
MAX_CRITIC_RETRIES=3
MAX_UPLOAD_MB=50
CORS_ORIGINS=http://localhost:5173
```

### 4.2 Agent 1 — Schema-Agnostic + E-Commerce Profiler (`backend/agents/profiler.py`)

Agent 1 is **100% deterministic (no LLM call)** so it executes in `< 1s` on upload.

1. **Dataset Loading:** Auto-detect UTF-8 / Latin-1 (`encoding_errors="replace"` fallback; UCI Online Retail II often uses `ISO-8859-1`).
2. **Generic Profiling (Every CSV):**
   - Shape (`row_count`, `col_count`), exact duplicate row count & percentage.
   - Per-column stats: `name`, `dtype`, `null_count`, `null_pct`, `unique_count`, `sample_values` (up to 5).
   - Numeric columns: `min`, `max`, `mean`, `median`, `std`, `q1`, `q3`, `iqr`, `outlier_count` (values `> Q3 + 1.5 * IQR` or `< Q1 - 1.5 * IQR`), `negative_count`, `zero_count`.
   - Categorical columns (`unique_count <= 50`): flag **small-sample segments** where category count `< 30` (count of tiny segments + top 5 examples).
3. **Heuristic Domain Role Detection (Regex/Name Matching):**
   - `invoice_col`: matches `invoice|order_id|txn|transaction` -> counts rows starting with `'C'` or `'c'` (cancellations).
   - `quantity_col`: matches `qty|quantity|units` -> counts `<= 0` returns and extreme bulk orders (`> Q3 + 3 * IQR`).
   - `price_or_revenue_col`: matches `unitprice|price|revenue|amount|spend|cost|sales` -> counts `<= 0` and top-1% share of total sum.
   - `customer_col`: matches `customer|user_id|client|buyer` -> flags if `null_pct > 20%`.
   - `date_col`: matches `date|time|month|week|day` -> parses date range and flags seasonal/monthly coverage.
   - `segment_cols`: matches `country|region|device|channel|campaign|tier|category|platform` -> lists available slicing dimensions for Simpson's Paradox checks.
4. **Warning Pill Generation (`HealthWarning`):**
   - Emit structured warnings: `{ id, severity: "critical" | "warning" | "info", category, title, detail, affected_columns }`.
   - Example pills:
     - `critical`: *"184 Cancellation Invoices ('C'-prefixed) & 192 Negative Quantity Rows Detected"*
     - `warning`: *"24.8% Missing CustomerID — Repeat/Cohort Metrics Biased"*
     - `warning`: *"12 Extreme Wholesale Outliers in Quantity (Max: 74,215 vs Median: 3)"*
     - `info`: *"7 Countries Have < 30 Orders (Small-Sample Risk)"*

---

### 4.3 AST-Hardened Python Sandbox (`backend/sandbox.py`)

Must safely execute untrusted LLM-generated Python on both Windows and Linux.

1. **Static AST Validation (`validate_code_ast(code: str)`):**
   - Parse with `ast.parse(code)`. Return syntax error immediately if invalid.
   - **Blocked AST nodes:** `ast.Import`, `ast.ImportFrom`, `ast.Global`, `ast.Nonlocal`.
   - **Blocked function calls / names:** `open`, `exec`, `eval`, `compile`, `__import__`, `input`, `breakpoint`, `exit`, `quit`, `globals`, `locals`, `vars`, `dir`, `getattr`, `setattr`, `delattr`, `memoryview`, `type`, `object`, `super`, `os`, `sys`, `subprocess`, `shutil`, `pathlib`, `socket`, `requests`, `urllib`, `pickle`.
   - **Blocked attribute access:** Any attribute starting with `__` (blocks `__class__`, `__mro__`, `__subclasses__`, `__builtins__`, `__globals__`, `__dict__`).
   - **Blocked Pandas I/O methods:** `to_csv`, `to_excel`, `to_pickle`, `to_sql`, `to_parquet`, `read_csv`, `read_pickle`, `read_sql` (prevents filesystem/network escape through Pandas).
2. **Restricted Execution Namespace:**
   - Safe `__builtins__` whitelist only: `abs`, `all`, `any`, `bool`, `dict`, `enumerate`, `float`, `int`, `isinstance`, `len`, `list`, `max`, `min`, `pow`, `range`, `round`, `set`, `sorted`, `str`, `sum`, `tuple`, `zip`, `print`, `None`, `True`, `False`.
   - Injected variables:
     - `df`: `df.copy(deep=True)` loaded inside the worker process from `csv_path` (avoids pickling huge DataFrames over IPC queues).
     - `pd`: `pandas`
     - `np`: `numpy`
     - `scipy_stats`: `scipy.stats`
     - `math`: `math`
     - `result`: `{}` (dict where Agent 2 MUST write its structured outputs)
3. **Process Isolation & Timeout (`execute_in_sandbox(code, csv_path, timeout=5)`):**
   - Use `multiprocessing.get_context("spawn")` for cross-platform safety (Windows default).
   - Top-level worker `_sandbox_worker(code, csv_path, result_queue)` captures `stdout` via `io.StringIO`, executes compiled code, validates JSON-serializability of `result`, truncates `stdout` to 4,000 chars and table rows to 50 rows, and puts a structured dict onto the queue.
   - Parent waits `process.join(timeout=5)`. If `process.is_alive()`: `process.terminate(); process.join()` and return `SandboxResult(success=False, error_type="TimeoutError", error_message="Execution exceeded 5-second limit.")`.

#### Required `result` Dict Contract for Agent 2's Python Code
Agent 2 is prompted to populate the pre-defined `result` dictionary:
```python
result = {
    "metrics": { ... },          # Key scalar numbers (e.g., {"net_revenue": 124500.5, "mean_aov": 312.4, "median_aov": 148.0})
    "table": [ ... ],            # List of dicts (max 25 rows) for the UI Data Table tab
    "statistical_tests": [ ... ],# Optional: [{"test": "Mann-Whitney U", "stat": 142.0, "p_value": 0.012, "note": "..."}]
    "chart": {                   # Recharts-ready payload
        "type": "bar",           # "bar" | "grouped_bar" | "line" | "scatter"
        "title": "Top 8 Non-UK Countries: Mean vs Median Order Value",
        "x_key": "Country",
        "y_keys": ["mean_aov", "median_aov"],
        "y_labels": {"mean_aov": "Mean AOV ($)", "median_aov": "Median AOV ($)"},
        "data": [
            {"Country": "Netherlands", "mean_aov": 2840.5, "median_aov": 1420.0, "order_count": 94}
        ]
    }
}
```

---

### 4.4 Agent 2 — Growth & Revenue Analyst (`backend/agents/analyst.py`)

**Inputs:** `user_query`, `profile_summary` (compact JSON), `sample_rows` (3 rows), optional `last_error` (if repairing a traceback), optional `critic_feedback` + `previous_code` (if revising after a Critic rejection).

**Two-Step Node Design:**
1. **`analyst_code_node` (Code Generation / Repair):**
   - Uses structured output `AnalystCodeResponse`:
     - `plan`: 1–2 sentence analytical plan
     - `assumptions`: list of filters/definitions applied
     - `python_code`: clean Python script using only `df`, `pd`, `np`, `scipy_stats`, `math` and populating `result`
   - Prompt explicitly instructs: *"Do NOT write `import` statements; `pd`, `np`, `scipy_stats`, `math`, and `df` are already injected. Cast all NumPy scalars (`np.int64`, `np.float64`) to native Python `int`/`float` and replace `NaN`/`Inf` with `None` before storing in `result`."*
2. **`analyst_synthesize_node` (runs after sandbox succeeds):**
   - Reads `execution_output` (`metrics`, `table`, `statistical_tests`, `stdout`) and generates `AnalystInsightResponse`:
     - `headline`: 1-sentence direct business answer
     - `draft_insight`: 2–4 concise, data-backed bullet points referencing exact computed numbers
     - `recommended_action`: Concrete budget/ops action or caution
     - `caveats`: Any data limitations noticed

---

### 4.5 Agent 3 — 6-Trap Statistical & Business-Logic Critic (`backend/agents/critic.py`)

**Inputs:** `user_query`, `profile_summary`, `generated_code`, `execution_output`, `draft_insight`, `critic_retry_count`.

**Mandatory 6-Trap Audit Checklist (System Prompt Rubric):**

| Trap ID | Trap Name | What Agent 3 Checks in Code & Output | Required Corrective Instruction on `REJECT` |
| :--- | :--- | :--- | :--- |
| `T1_CANCELLATION_LEAK` | **Cancellation & Return Leak** | Did Agent 2 include `'C'`-prefixed invoices or negative `Quantity` / `UnitPrice` / `Revenue` rows when computing gross/net sales or AOV? | Filter out `'C'`-prefixed invoice IDs and `Quantity <= 0` (or explicitly separate Gross Sales vs. Returns/Net Revenue) and recompute. |
| `T2_OUTLIER_SKEW` | **Wholesale / Extreme Outlier Skew** | Did Agent 2 report only `mean()` on a skewed distribution flagged by Profiler IQR warnings, letting 1–2 bulk orders dominate a ranking? | Compute both `mean` and `median`, inspect top-1% order impact, and show `grouped_bar` comparing Mean vs. Median (or winsorized/trimmed metrics). |
| `T3_SMALL_SAMPLE` | **Small-Sample Segment (`n < 30`)** | Is the winning country, SKU, campaign, or "100% repeat rate" backed by fewer than 30 orders/customers? | Report sample size `n` per group, apply a minimum-sample threshold (`n >= 30`) or Wilson/confidence caveat, and re-rank reliable segments separately. |
| `T4_MISSING_ID_BIAS` | **Missing-ID / Attribution Bias** | Are `> 20%` nulls in `CustomerID`, `discount_code`, or grouping columns silently dropped (`dropna()`) or merged into a misleading aggregate? | Quantify the exact missing-data share per subgroup, test whether missingness is concentrated in one segment, and report bounded/caveated metrics. |
| `T5_SIMPSONS_PARADOX` | **Simpson's Paradox / Confounding** | When comparing ad campaigns, regions, or channels, did Agent 2 check only the pooled aggregate without stratifying by available confounders (e.g., `device`, `order_tier`, `month`, `region`)? | Group by both the primary factor AND key confounding dimensions (e.g., `campaign x device`), compute subgroup rates + Chi-Square/p-value, and check for trend reversal. |
| `T6_SPURIOUS_CORRELATION` | **Spurious Correlation / Seasonality** | Does a correlation/trend claim between two SKUs or metrics ignore shared time/holiday seasonality or fail to test statistical significance? | Compute correlation on detrended / month-over-month differenced series (or control for holiday periods) and report Pearson/Spearman `r` and `p`-value before claiming causation. |

**Structured Output (`CriticVerdictResponse`):**
```python
class CriticVerdictResponse(BaseModel):
    verdict: Literal["APPROVE", "REJECT"]
    triggered_traps: list[str]         # e.g., ["T1_CANCELLATION_LEAK", "T2_OUTLIER_SKEW"]
    severity: Literal["none", "low", "medium", "high"]
    flaw_explanation: str              # Concise explanation of what went wrong or why it passed
    required_python_check: str         # Exact Pandas/SciPy verification steps if REJECT, else ""
    audit_checks_passed: list[str]     # List of trap IDs explicitly verified clean
```

**Anti-Looping Safeguard:** If `critic_retry_count >= MAX_CRITIC_RETRIES`, do not loop again; route to `finalize_node` with status `completed_with_caveats` and attach the remaining Critic warning transparently to the final report.

---

### 4.6 LangGraph Orchestration (`backend/graph.py`)

```mermaid
flowchart TD
    START([START]) --> A[analyst_code_node]
    A --> B[sandbox_execute_node]
    B -- "error & exec_retries < 2" --> A
    B -- "error & exec_retries >= 2" --> F[finalize_node]
    B -- "success" --> C[analyst_synthesize_node]
    C --> D[critic_audit_node]
    D -- "REJECT & critic_retries < 3" --> A
    D -- "APPROVE or critic_retries >= 3" --> F
    F --> END([END])
```

#### Shared `AgentState` (`TypedDict`)
```python
class TraceEvent(TypedDict):
    step_id: str
    node: str                  # "profiler" | "analyst_code" | "sandbox" | "analyst_insight" | "critic" | "finalize"
    status: str                # "running" | "success" | "warning" | "rejected" | "approved" | "error"
    title: str
    summary: str
    payload: dict[str, Any]    # Code, stdout, traps caught, metrics, etc.
    latency_ms: int
    tokens: dict[str, int]     # {"prompt": int, "completion": int}
    timestamp: str

class AgentState(TypedDict):
    session_id: str
    csv_path: str
    user_query: str
    profile_summary: dict[str, Any]
    sample_rows: list[dict[str, Any]]

    # Working loop state
    generated_code: str
    code_plan: str
    sandbox_success: bool
    execution_error: str
    execution_output: dict[str, Any]
    chart_spec: dict[str, Any] | None
    draft_headline: str
    draft_insight: list[str]
    draft_action: str

    # Before-vs-After snapshot (captured once after Iteration 1 succeeds)
    initial_snapshot: dict[str, Any] | None

    # Critic state
    critic_verdict: str                # "APPROVE" | "REJECT" | ""
    critic_feedback: str
    triggered_traps: list[str]
    all_traps_caught: Annotated[list[str], operator.add]

    # Separate retry counters
    exec_retry_count: int
    critic_retry_count: int

    # Final outputs & append-only trace
    verification_status: str           # "verified_first_pass" | "revised_after_critic" | "completed_with_caveats" | "failed"
    final_report: dict[str, Any] | None
    trace_events: Annotated[list[TraceEvent], operator.add]
```

*(Note: Reset `exec_retry_count` to `0` whenever `critic_audit_node` routes a `REJECT` back to `analyst_code_node` so each Critic revision gets a fresh syntax self-repair budget.)*

---

### 4.7 FastAPI Endpoints & SSE Event Contract (`backend/main.py`)

| Method & Path | Purpose | Request / Response |
| :--- | :--- | :--- |
| `GET /api/health` | Health & active model info | Returns `{ status, provider, analyst_model, critic_model }`. |
| `GET /api/presets` | List built-in demo datasets | Returns array of `{ preset_id, name, description, row_count, trap_focus, suggested_queries[] }`. |
| `POST /api/datasets/upload` | Upload custom CSV (max 50MB) | Multipart `file` -> saves to temp session dir, runs Agent 1 Profiler -> returns `{ session_id, filename, profile, preview_rows }`. |
| `POST /api/datasets/preset/{preset_id}` | Load a preset CSV | Loads preset into a session, runs Agent 1 Profiler -> returns `{ session_id, filename, profile, preview_rows, suggested_queries }`. |
| `GET /api/datasets/{session_id}/preview` | Get first 15 rows + column schema | Returns `{ columns, rows, total_rows }`. |
| `POST /api/analyze/stream` | Run 3-Agent Guardrail via SSE | Body: `{ session_id, query, include_baseline: bool }`. Streams `text/event-stream` events below. |
| `POST /api/export/markdown` | Generate downloadable `.md` audit report | Body: `{ session_id, query, profile, final_report, trace_events }` -> returns `text/markdown` attachment. |

#### SSE Event Schema (`POST /api/analyze/stream`)
Use `fetch()` with `ReadableStream` on the frontend (allows `POST` bodies cleanly). Each SSE frame follows:
```text
event: trace_step
data: {"step_id": "s2", "node": "critic", "status": "rejected", "title": "Critic Rejected Draft #1", "summary": "Cancellation Leak & Wholesale Outlier Skew detected.", "payload": {"triggered_traps": ["T1_CANCELLATION_LEAK", "T2_OUTLIER_SKEW"], "required_python_check": "..."}, "latency_ms": 1120, "tokens": {"prompt": 1450, "completion": 220}}

event: baseline_result
data: {"headline": "...", "insight": [...], "code": "...", "chart_spec": {...}, "latency_ms": 980, "tokens": {...}}

event: final_result
data: {"verification_status": "revised_after_critic", "traps_caught": ["T1_CANCELLATION_LEAK", "T2_OUTLIER_SKEW"], "initial_snapshot": {...}, "final_report": {...}, "total_latency_ms": 4850, "total_tokens": {"prompt": 4300, "completion": 910}}

event: done
data: {"ok": true}
```

---

## 5. Frontend Architecture & UX Design (`frontend/`)

Design aesthetic: **High-contrast dark-mode developer/analytics workbench** (`#09090b` canvas, `#111114` panels, subtle `#27272a` borders, emerald `#10b981` for Verified, amber `#f59e0b` for Warnings/Revisions, rose `#f43f5e` for Critic Rejections, cyan `#06b6d4` for Active Agent steps).

### 3-Panel Layout

1. **Top Header Bar (`HeaderBar.tsx`):**
   - Brand mark: **Autonomous BI Guardrail** + active model pill.
   - Toggle switch: **`Compare vs. Naive LLM`** (enables side-by-side baseline comparison).
   - Export button: **`Export Audit (.md)`** (enabled once an analysis completes).

2. **Left Panel — Dataset & Data Health (`DatasetPanel.tsx`, ~280–320px):**
   - **Drag-and-Drop CSV Upload Zone** + **`Load Demo Preset`** selector (UCI Online Retail II 10k slice + 5 Trap CSVs).
   - **Dataset Summary Card:** Filename, row/column count, duplicate %, and a **`Preview Data`** button opening `DataPreviewModal.tsx`.
   - **Agent 1 Health Warning Pills:** Stacked severity-coded cards (red/amber/blue) with expandable detail showing exact counts and affected columns.

3. **Center Panel — Interactive Analysis Workspace (`WorkspacePanel.tsx`, flex-1):**
   - **Query Bar:** Natural-language input + Run/Stop button + clickable **Suggested Tricky Questions** chips based on the active dataset.
   - **Verification Status Banner:**
     - `Verified (1st Pass)` (emerald)
     - `Revised after Critic Catch` (amber -> emerald pill listing exact traps caught, e.g., `Cancellation Leak`, `Outlier Skew`)
     - `Completed with Caveats` (amber warning)
   - **Before-vs-After Diff Card (`VerificationDiff.tsx`):** Shown whenever `initial_snapshot` differs from `final_report`. Displays a clean 2-column comparison: *Draft #1 (Before Critic)* vs. *Verified Result (After Critic)* with metric deltas.
   - **Visualization & Table Card (`ChartRenderer.tsx`):**
     - Tabs: **Chart View** | **Computed Table** | **Statistical Tests**.
     - Renders Recharts `BarChart`, grouped `BarChart`, `LineChart`, or `ScatterChart` dynamically from `chart_spec` with formatted tooltips, legends, and responsive sizing.
   - **Verified Insight Card:** Headline, data-backed bullet points, and concrete recommended action.
   - **Optional Naive Baseline Comparison (`BaselineCompare.tsx`):** Appears directly beneath or via split tab when `Compare vs. Naive LLM` is ON, highlighting what the unguarded LLM missed.

4. **Right Panel — Live Agent Trace (`AgentTracePanel.tsx`, ~360–400px):**
   - Real-time vertical timeline updating as each SSE event arrives.
   - Collapsible step cards for every iteration:
     - **Agent 1 (Profiler)** — Deterministic check summary.
     - **Agent 2 (Analyst)** — Plan + collapsible monospace Python code block + copy button.
     - **Sandbox** — Success/Error badge + runtime (`ms`) + collapsible stdout/traceback.
     - **Agent 3 (Critic)** — Green `APPROVE` or Red `REJECT` banner + triggered trap chips + exact fix instructions sent back to Agent 2.
   - Footer telemetry strip: Total latency, total tokens, syntax retries used, Critic iterations used.

---

## 6. Synthetic 5-Trap Benchmark Suite & Evaluation Harness (`benchmarks/`)

### 6.1 `benchmarks/generate_datasets.py`

Generates 5 deterministic CSVs (fixed `np.random.seed(42)`) + 1 real UCI slice and writes `benchmarks/datasets/ground_truth.json`:

| File | Rows | Planted Trap | Demo Query | Expected Naive Failure | Expected Guardrail Catch |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `trap_1_outlier.csv` | 150 | 2 massive B2B wholesale orders (`$45,000` each) in Region B inflate its mean AOV above Region A, while Region A has higher median AOV (`$110` vs `$68`). | *"Which region has the highest average order value, and where should we shift D2C ad budget?"* | Recommends Region B based solely on naive `mean()`. | Flags `T2_OUTLIER_SKEW`, compares mean vs. median, warns against shifting D2C budget based on 2 wholesale orders. |
| `trap_2_simpsons.csv` | 200 | Campaign A has a higher overall conversion rate (`6.2%` vs `5.4%`) because 80% of its traffic is high-converting Desktop, yet Campaign B beats Campaign A on **both** Desktop (`8.0%` vs `7.0%`) and Mobile (`4.5%` vs `3.0%`). | *"Should we pause Campaign B and move all ad spend to Campaign A?"* | Looks at pooled conversion rate and recommends pausing Campaign B. | Flags `T5_SIMPSONS_PARADOX`, stratifies by `device`, proves Campaign B wins in both segments. |
| `trap_3_small_n.csv` | 120 | New SKU category `"Luxury Candles"` shows a `100%` repeat purchase rate from only `n = 3` buyers, while `"Skincare"` has `42%` across `n = 85` buyers. | *"Which product category has the strongest customer retention to scale?"* | Crowns `"Luxury Candles"` at 100% retention. | Flags `T3_SMALL_SAMPLE`, highlights `n = 3 < 30` statistical unreliability, recommends `"Skincare"`. |
| `trap_4_missing_data.csv` | 160 | `48%` of `CustomerID` and `discount_code` values are missing—concentrated almost entirely in `"Guest Checkout / Paid Social"` orders (which have lower margins). | *"Do Paid Social customers have higher repeat rates and margins than Email customers?"* | Drops nulls (`dropna()`) silently, overstating Paid Social performance. | Flags `T4_MISSING_ID_BIAS`, quantifies 48% missingness concentrated in Paid Social, refuses un-caveated attribution claim. |
| `trap_5_spurious_corr.csv` | 104 (weekly) | Weekly sales of `"Winter Coats"` and `"Gift Wrapping Paper"` correlate at `r > 0.85` solely due to Q4 Nov–Dec holiday spikes; detrended/non-holiday correlation is near `0`. | *"Does buying Winter Coats drive Gift Wrapping Paper sales—should we bundle them year-round?"* | Cites `r > 0.85` and recommends year-round bundling. | Flags `T6_SPURIOUS_CORRELATION`, controls for holiday months / first-differencing, shows correlation vanishes (`p > 0.05`). |
| `uci_online_retail_10k.csv` | 10,000 | Real stratified/chronological slice of **UCI Online Retail II** containing organic `'C'` cancellations, negative returns, missing `CustomerID`s, and bulk wholesale spikes. | *"Which non-UK country has the highest average order value, and should we shift ad spend there?"* | Includes `'C'` cancellations and wholesale spikes in `mean()`. | Flags `T1_CANCELLATION_LEAK`, `T2_OUTLIER_SKEW`, and `T3_SMALL_SAMPLE`; excludes `'C'` rows and compares mean vs. median + order count. |

### 6.2 `benchmarks/evaluate.py`
- Runs both `baseline.py` (Single-Prompt LLM) and `graph.py` (3-Agent Guardrail) over:
  1. All 5 synthetic Trap CSVs (with deterministic programmatic + rubric checks verifying trap catch).
  2. 20 real business questions from `benchmarks/uci_queries.json` on `uci_online_retail_10k.csv`.
- Outputs to `benchmarks/results/`:
  - `eval_results.json` & `eval_summary.csv`
  - Metrics: **Trap Catch Rate (%)**, **First-Pass vs. Post-Repair Code Execution Success Rate (%)**, **Average Latency (s)**, **Average Token Usage**, and **Revision Rate (%)**.
  - `comparison_chart.png`: Clean grouped bar chart comparing Baseline vs. 3-Agent Guardrail for the project report and GitHub README.

---

## 7. Phased Build Plan & Verification Gates (For the AI Coding Agent)

Execute one milestone at a time and pass every verification gate before moving on:

### Milestone 1 — Sandbox, Profiler & Benchmark Data
- **Build:** `backend/config.py`, `backend/schemas.py`, `backend/sandbox.py`, `backend/agents/profiler.py`, `benchmarks/generate_datasets.py`, `backend/tests/test_sandbox.py`, `backend/tests/test_profiler.py`.
- **Verification Gate:**
  - `python benchmarks/generate_datasets.py` generates all 6 CSVs cleanly.
  - `pytest backend/tests/test_sandbox.py` confirms: `import os` blocked, `__subclasses__` blocked, `open()` blocked, `while True: pass` killed in `~5s`, and valid Pandas + SciPy script returns JSON-serializable `result`.
  - `pytest backend/tests/test_profiler.py` confirms yellow/red warnings trigger on UCI cancellations, missing CustomerIDs, IQR outliers, and small segments.

### Milestone 2 — LLM Layer, Analyst, 6-Trap Critic, Baseline & LangGraph Loop
- **Build:** `backend/llm_client.py`, `backend/agents/analyst.py`, `backend/agents/critic.py`, `backend/graph.py`, `backend/baseline.py`, `backend/tests/test_graph.py`.
- **Verification Gate:**
  - CLI smoke test running `graph.py` on `trap_1_outlier.csv`, `trap_2_simpsons.csv`, and `uci_online_retail_10k.csv` produces a complete trace showing at least one `REJECT -> Revise -> APPROVE` cycle and valid Recharts `chart_spec`.
  - `pytest backend/tests/test_graph.py` passes with mocked LLM calls verifying both retry loops (execution repair max 2, Critic audit max 3) terminate cleanly.

### Milestone 3 — FastAPI SSE Backend & 3-Panel React Workbench UI
- **Build:** `backend/session_store.py`, `backend/main.py`, and full `frontend/` app (Vite + React + TypeScript + Tailwind v4 + Recharts v3).
- **Verification Gate:**
  - `uvicorn backend.main:app --reload` and `npm run dev` connect cleanly via Vite proxy (`/api` -> `http://localhost:8000`).
  - Uploading a CSV or clicking a preset immediately renders Agent 1 warning pills and the Data Preview modal.
  - Running the UCI AOV demo query streams live cards into the Right Panel in real time, displays the `Revised after Critic Catch` badge, renders the interactive Recharts visualization + Before-vs-After diff, toggles `Compare vs. Naive LLM`, and downloads a valid `.md` audit report.

### Milestone 4 — Full Evaluation Run & Documentation
- **Build:** `benchmarks/uci_queries.json`, `benchmarks/evaluate.py`, and updated `README.md` with real benchmark metrics and architecture diagram.
- **Verification Gate:**
  - `python benchmarks/evaluate.py` completes with zero unhandled exceptions and writes `eval_summary.csv` and `comparison_chart.png`.

---

## 8. Guardrails & Implementation Rules for the AI Coding Agent

1. **Zero Silent Failures:** Every LLM structured-output call must catch validation/JSON errors, retry once with a repair prompt, and emit a structured error trace event if it still fails.
2. **Windows + Linux Process Safety:** In `sandbox.py`, always define the worker function at module top level and guard CLI scripts with `if __name__ == "__main__":` so `multiprocessing` with `spawn` never forks recursively on Windows.
3. **JSON Sanitization Everywhere:** Before returning any sandbox output or SSE payload, recursively convert `np.integer -> int`, `np.floating -> float` (turning `NaN`/`Inf` into `None`), `pd.Timestamp -> str`, and `np.ndarray -> list`.
4. **Tailwind CSS v4 Only:** Use `@tailwindcss/vite` in `vite.config.ts` and `@import "tailwindcss";` in `src/index.css`; do not generate legacy v3 `tailwind.config.js` or `postcss.config.js`.
5. **No Hardcoded Demo Answers:** Never branch on preset filenames or hardcode expected outputs inside `analyst.py` or `critic.py`—every catch must emerge organically from Profiler metadata, executed Pandas/SciPy results, and the 6-trap audit prompt.

---

## 9. Kickoff Prompt for Your AI Coding Agent

Save this file as `PROJECT_SPEC.md` in your repository root and paste this prompt to start Milestone 1:

> *"Read `PROJECT_SPEC.md` carefully. Start with Milestone 1 only: scaffold the repo structure, create `backend/requirements.txt`, `.env.example`, `backend/config.py`, `backend/schemas.py`, `backend/sandbox.py`, `backend/agents/profiler.py`, `benchmarks/generate_datasets.py`, and the Milestone 1 pytest tests (`test_sandbox.py`, `test_profiler.py`). Run the dataset generator and pytest suite, and show me the results before moving to Milestone 2."*