"""FastAPI application with REST endpoints and real-time SSE streaming."""

from __future__ import annotations

import asyncio
import json
from typing import Any, AsyncGenerator

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse

from backend.agents.profiler import compact_profile_for_prompt
from backend.baseline import run_naive_baseline
from backend.config import get_settings
from backend.graph import build_guardrail_graph, create_initial_state
from backend.sandbox import sanitize_json
from backend.schemas import AnalyzeRequest, ExportMarkdownRequest
from backend.session_store import PRESET_CATALOG, session_store

settings = get_settings()

app = FastAPI(
    title="Autonomous BI Guardrail API",
    version="1.0.0",
    description="3-Agent Self-Verifying E-Commerce & Ad-Spend Auditor",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins + ["http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _format_sse(event: str, data: Any) -> str:
    payload = json.dumps(sanitize_json(data))
    return f"event: {event}\ndata: {payload}\n\n"


@app.get("/api/health")
async def health() -> dict[str, Any]:
    cfg = get_settings()
    return {
        "status": "ok",
        "provider": cfg.llm_provider,
        "analyst_model": cfg.analyst_model,
        "critic_model": cfg.critic_model,
        "baseline_model": cfg.baseline_model,
        "api_key_configured": bool(cfg.llm_api_key),
    }


@app.get("/api/presets")
async def list_presets() -> list[dict[str, Any]]:
    return [
        {
            "preset_id": p["preset_id"],
            "name": p["name"],
            "description": p["description"],
            "row_count": p["row_count"],
            "trap_focus": p["trap_focus"],
            "suggested_queries": p["suggested_queries"],
        }
        for p in PRESET_CATALOG
    ]


@app.post("/api/datasets/upload")
async def upload_dataset(file: UploadFile = File(...)) -> dict[str, Any]:
    cfg = get_settings()
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are supported.")

    content = await file.read()
    max_bytes = cfg.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {cfg.max_upload_mb}MB upload limit.",
        )
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded CSV file is empty.")

    try:
        sess = session_store.create_from_upload(file.filename, content)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse CSV: {exc}") from exc

    return {
        "session_id": sess.session_id,
        "filename": sess.filename,
        "profile": sess.profile.model_dump(),
        "preview_rows": sess.preview_rows,
        "suggested_queries": sess.suggested_queries,
    }


@app.post("/api/datasets/preset/{preset_id}")
async def load_preset(preset_id: str) -> dict[str, Any]:
    try:
        sess = session_store.create_from_preset(preset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "session_id": sess.session_id,
        "filename": sess.filename,
        "profile": sess.profile.model_dump(),
        "preview_rows": sess.preview_rows,
        "suggested_queries": sess.suggested_queries,
    }


@app.get("/api/datasets/{session_id}/preview")
async def get_preview(session_id: str) -> dict[str, Any]:
    sess = session_store.get(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")

    return {
        "columns": [c.model_dump() for c in sess.profile.columns],
        "rows": sess.preview_rows,
        "total_rows": sess.profile.row_count,
    }


@app.post("/api/analyze/stream")
async def analyze_stream(req: AnalyzeRequest) -> StreamingResponse:
    sess = session_store.get(req.session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    profile_summary = compact_profile_for_prompt(sess.profile)
    sample_rows = sess.preview_rows[:3]
    col_names = [c.name for c in sess.profile.columns]

    async def event_generator() -> AsyncGenerator[str, None]:
        graph = build_guardrail_graph()
        initial_state = create_initial_state(
            session_id=sess.session_id,
            csv_path=sess.csv_path,
            user_query=req.query.strip(),
            profile_summary=profile_summary,
            sample_rows=sample_rows,
        )

        # Optionally launch baseline concurrently in a thread
        baseline_task = None
        if req.include_baseline:
            baseline_task = asyncio.create_task(
                asyncio.to_thread(
                    run_naive_baseline,
                    sess.csv_path,
                    req.query.strip(),
                    col_names,
                    sample_rows,
                )
            )

        # Emit Agent 1 Profiler summary step immediately
        profiler_event = {
            "step_id": "profiler",
            "node": "profiler",
            "status": "warning" if sess.profile.warnings else "success",
            "title": f"Profiler: {len(sess.profile.warnings)} Health Warnings Detected",
            "summary": (
                f"Profiled {sess.profile.row_count:,} rows × {sess.profile.col_count} cols "
                f"({sess.profile.duplicate_pct}% duplicates)."
            ),
            "payload": {
                "warnings": [w.model_dump() for w in sess.profile.warnings],
                "domain_roles": sess.profile.domain_roles.model_dump(),
            },
            "latency_ms": 0,
            "tokens": {"prompt": 0, "completion": 0},
        }
        yield _format_sse("trace_step", profiler_event)

        final_state: dict[str, Any] = dict(initial_state)
        all_events: list[dict[str, Any]] = []

        # Stream LangGraph node updates
        try:
            async for chunk in graph.astream(initial_state, stream_mode="updates"):
                for _node_name, node_update in chunk.items():
                    if not isinstance(node_update, dict):
                        continue
                    for k, v in node_update.items():
                        if k == "trace_events":
                            for ev in v:
                                all_events.append(ev)
                                yield _format_sse("trace_step", ev)
                        elif k == "all_traps_caught":
                            existing = final_state.get("all_traps_caught", [])
                            final_state["all_traps_caught"] = existing + list(v)
                        else:
                            final_state[k] = v
        except Exception as exc:
            err_ev = {
                "step_id": "graph_err",
                "node": "finalize",
                "status": "error",
                "title": "Pipeline Error",
                "summary": str(exc),
                "payload": {"error": str(exc)},
                "latency_ms": 0,
                "tokens": {"prompt": 0, "completion": 0},
            }
            yield _format_sse("trace_step", err_ev)
            final_state["verification_status"] = "failed"
            final_state["final_report"] = {
                "verification_status": "failed",
                "status_label": "Pipeline Error",
                "headline": str(exc),
                "insight": [],
                "recommended_action": "Verify your .env LLM_API_KEY and model configuration.",
                "metrics": {},
                "table": [],
                "statistical_tests": [],
                "chart_spec": None,
                "final_code": final_state.get("generated_code", ""),
                "traps_caught": [],
            }

        if baseline_task is not None:
            try:
                baseline_res = await baseline_task
                yield _format_sse("baseline_result", baseline_res)
            except Exception as exc:
                yield _format_sse(
                    "baseline_result",
                    {
                        "success": False,
                        "headline": "Baseline failed",
                        "insight": [str(exc)],
                        "code": "",
                        "chart_spec": None,
                        "latency_ms": 0,
                        "tokens": {"prompt": 0, "completion": 0},
                    },
                )

        total_latency = sum(int(e.get("latency_ms", 0) or 0) for e in all_events)
        total_prompt = sum(
            int((e.get("tokens") or {}).get("prompt", 0) or 0) for e in all_events
        )
        total_completion = sum(
            int((e.get("tokens") or {}).get("completion", 0) or 0) for e in all_events
        )
        traps_caught = list(
            dict.fromkeys(final_state.get("all_traps_caught", []))
        )

        yield _format_sse(
            "final_result",
            {
                "verification_status": final_state.get("verification_status", "failed"),
                "traps_caught": traps_caught,
                "initial_snapshot": final_state.get("initial_snapshot"),
                "final_report": final_state.get("final_report"),
                "total_latency_ms": total_latency,
                "total_tokens": {
                    "prompt": total_prompt,
                    "completion": total_completion,
                },
            },
        )
        yield _format_sse("done", {"ok": True})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.post("/api/export/markdown")
async def export_markdown(req: ExportMarkdownRequest) -> Response:
    report = req.final_report or {}
    profile = req.profile or {}
    warnings = profile.get("warnings", []) or []
    traps = report.get("traps_caught", []) or []
    insights = report.get("insight", []) or []
    final_code = report.get("final_code", "")

    lines = [
        "# Autonomous BI Guardrail — Audit Report",
        "",
        f"**Query:** {req.query}",
        f"**Verification Status:** {report.get('status_label', report.get('verification_status', 'Unknown'))}",
        f"**Dataset:** {profile.get('row_count', '?')} rows × {profile.get('col_count', '?')} columns",
        "",
        "## 1. Agent 1 — Dataset Health Warnings",
    ]
    if warnings:
        for w in warnings:
            lines.append(
                f"- **[{w.get('severity', 'info').upper()}] {w.get('title', '')}**: {w.get('detail', '')}"
            )
    else:
        lines.append("- No dataset health warnings flagged.")

    lines.extend(["", "## 2. Traps Caught by Critic (Agent 3)"])
    if traps:
        for t in traps:
            lines.append(f"- `{t}`")
    else:
        lines.append("- None (verified on first pass).")

    lines.extend(
        [
            "",
            "## 3. Verified Executive Answer",
            f"**Headline:** {report.get('headline', '')}",
            "",
        ]
    )
    for item in insights:
        lines.append(f"- {item}")

    if report.get("recommended_action"):
        lines.extend(["", f"**Recommended Action:** {report['recommended_action']}"])

    lines.extend(
        [
            "",
            "## 4. Final Verified Python Script",
            "```python",
            final_code,
            "```",
            "",
        ]
    )

    md_content = "\n".join(lines)
    return Response(
        content=md_content,
        media_type="text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="bi_audit_{req.session_id}.md"'
        },
    )


def _pdf_safe(text: Any) -> str:
    """Sanitize text for built-in PDF latin-1 fonts."""
    s = str(text or "")
    s = s.replace("\u2014", "-").replace("\u2013", "-").replace("\u2022", "*")
    s = s.replace("\u2018", "'").replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    return s.encode("latin-1", "replace").decode("latin-1")


@app.post("/api/export/pdf")
async def export_pdf(req: ExportMarkdownRequest) -> Response:
    from fpdf import FPDF

    report = req.final_report or {}
    profile = req.profile or {}
    warnings = profile.get("warnings", []) or []
    traps = report.get("traps_caught", []) or []
    insights = report.get("insight", []) or []
    metrics = report.get("metrics", {}) or {}
    stat_tests = report.get("statistical_tests", []) or []

    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    # Title
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 10, "Autonomous BI Guardrail - Audit Report", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    # Metadata
    pdf.set_font("Helvetica", "", 10)
    status_label = report.get("status_label", report.get("verification_status", "Unknown"))
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 6, _pdf_safe(f"Query: {req.query}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 6, _pdf_safe(f"Verification Status: {status_label}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(
        0,
        6,
        _pdf_safe(f"Dataset: {profile.get('row_count', '?')} rows x {profile.get('col_count', '?')} columns"),
        new_x="LMARGIN",
        new_y="NEXT",
    )
    pdf.ln(4)

    # Section 1: Profiler Warnings
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "1. Agent 1 - Dataset Health Warnings", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    if warnings:
        for w in warnings:
            sev = str(w.get("severity", "info")).upper()
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(
                0,
                5.5,
                _pdf_safe(f"- [{sev}] {w.get('title', '')}: {w.get('detail', '')}"),
                new_x="LMARGIN",
                new_y="NEXT",
            )
    else:
        pdf.cell(0, 6, "- No dataset health warnings flagged.", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # Section 2: Traps Caught
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "2. Traps Caught by Critic (Agent 3)", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    if traps:
        for t in traps:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(0, 6, _pdf_safe(f"- {t}"), new_x="LMARGIN", new_y="NEXT")
    else:
        pdf.cell(0, 6, "- None (verified on first pass).", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    # Section 3: Executive Answer
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "3. Verified Executive Answer", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_x(pdf.l_margin)
    pdf.multi_cell(0, 6, _pdf_safe(f"Headline: {report.get('headline', '')}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(1)
    pdf.set_font("Helvetica", "", 10)
    for item in insights:
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(0, 5.5, _pdf_safe(f"- {item}"), new_x="LMARGIN", new_y="NEXT")
    if report.get("recommended_action"):
        pdf.ln(1)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_x(pdf.l_margin)
        pdf.multi_cell(
            0,
            5.5,
            _pdf_safe(f"Recommended Action: {report['recommended_action']}"),
            new_x="LMARGIN",
            new_y="NEXT",
        )

    # Section 4: Key Metrics & Statistical Tests (executive summary, no raw code)
    if metrics or stat_tests:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "4. Key Metrics & Statistical Verification", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 10)
        for k, v in list(metrics.items())[:12]:
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(0, 5.5, _pdf_safe(f"- {k}: {v}"), new_x="LMARGIN", new_y="NEXT")
        for st in stat_tests:
            test_name = st.get("test", "Test")
            stat_val = st.get("stat")
            p_val = st.get("p_value")
            note = st.get("note", "")
            pdf.set_x(pdf.l_margin)
            pdf.multi_cell(
                0,
                5.5,
                _pdf_safe(f"- {test_name} (stat={stat_val}, p={p_val}): {note}"),
                new_x="LMARGIN",
                new_y="NEXT",
            )

    pdf_bytes = bytes(pdf.output())
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="bi_audit_{req.session_id}.pdf"'
        },
    )
