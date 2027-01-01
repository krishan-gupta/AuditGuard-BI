"""FastAPI application with REST endpoints and real-time SSE streaming."""

from __future__ import annotations

import asyncio
import json
import uuid
from pathlib import Path
from typing import Any, AsyncGenerator

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse

from backend.agents.analyst import suggest_questions_for_dataset
from backend.agents.profiler import compact_profile_for_prompt
from backend.core.config import get_settings
from backend.core.schemas import AnalyzeRequest, ExportMarkdownRequest, SuggestQuestionsRequest
from backend.core.session_store import PRESET_CATALOG, session_store
from backend.pipeline.baseline import run_naive_baseline
from backend.pipeline.graph import (
    RunCancelledError,
    build_guardrail_graph,
    create_initial_state,
    is_run_cancelled,
    mark_run_cancelled,
    mark_session_cancelled,
    register_session_run,
)
from backend.pipeline.pdf_report import generate_audit_pdf
from backend.pipeline.sandbox import sanitize_json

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
        "max_upload_mb": cfg.max_upload_mb,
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
    fname = (file.filename or "").lower()
    if not fname or not fname.endswith((".csv", ".xlsx", ".xls")):
        raise HTTPException(
            status_code=400,
            detail="Only .csv, .xlsx, and .xls files are supported.",
        )

    cfg.sessions_dir.mkdir(parents=True, exist_ok=True)
    safe_name = Path(file.filename or "dataset.csv").name or "dataset.csv"
    tmp_path = cfg.sessions_dir / f"_upload_{uuid.uuid4().hex[:12]}_{safe_name}"
    max_bytes = cfg.max_upload_mb * 1024 * 1024
    total_bytes = 0

    try:
        with tmp_path.open("wb") as out_fh:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds {cfg.max_upload_mb}MB upload limit.",
                    )
                out_fh.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty.")

        sess = await asyncio.to_thread(
            session_store.create_from_file, safe_name, tmp_path
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to parse dataset: {exc}") from exc
    finally:
        tmp_path.unlink(missing_ok=True)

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


@app.post("/api/datasets/{session_id}/suggestions")
async def refresh_suggestions(
    session_id: str,
    req: SuggestQuestionsRequest | None = None,
) -> dict[str, Any]:
    sess = session_store.get(session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")

    exclude = (req.exclude_questions if req else None) or sess.suggested_queries
    profile_summary = compact_profile_for_prompt(sess.profile)
    new_queries = await asyncio.to_thread(
        suggest_questions_for_dataset,
        sess.profile,
        profile_summary,
        sess.preview_rows,
        None,
        exclude,
    )
    sess.suggested_queries = new_queries
    return {"suggested_queries": new_queries}


@app.post("/api/analyze/stop/{session_id}")
async def stop_analyze(session_id: str) -> dict[str, Any]:
    mark_session_cancelled(session_id)
    return {"ok": True, "session_id": session_id}


@app.post("/api/analyze/stream")
async def analyze_stream(req: AnalyzeRequest, request: Request) -> StreamingResponse:
    sess = session_store.get(req.session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    run_id = uuid.uuid4().hex[:12]
    register_session_run(sess.session_id, run_id)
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
            run_id=run_id,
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
        stopped = False

        # Stream LangGraph node updates with 0.3s cancellation/disconnect polling
        stream_iter = graph.astream(initial_state, stream_mode="updates").__aiter__()
        pending_task: asyncio.Task[Any] | None = None
        try:
            while True:
                if is_run_cancelled(run_id) or await request.is_disconnected():
                    mark_run_cancelled(run_id)
                    stopped = True
                    break

                if pending_task is None:
                    pending_task = asyncio.create_task(stream_iter.__anext__())

                done, _ = await asyncio.wait({pending_task}, timeout=0.3)
                if not done:
                    continue

                try:
                    chunk = pending_task.result()
                except StopAsyncIteration:
                    pending_task = None
                    break
                pending_task = None

                if is_run_cancelled(run_id) or await request.is_disconnected():
                    mark_run_cancelled(run_id)
                    stopped = True
                    break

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
        except RunCancelledError:
            stopped = True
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
        finally:
            if pending_task is not None and not pending_task.done():
                pending_task.cancel()

        if stopped or is_run_cancelled(run_id) or await request.is_disconnected():
            if baseline_task is not None and not baseline_task.done():
                baseline_task.cancel()
            return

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
                "total_latency_s": round(total_latency / 1000, 2),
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


@app.post("/api/analyze/baseline")
async def analyze_baseline(req: AnalyzeRequest) -> dict[str, Any]:
    sess = session_store.get(req.session_id)
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")
    if not req.query.strip():
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    col_names = [c.name for c in sess.profile.columns]
    sample_rows = sess.preview_rows[:3]
    return await asyncio.to_thread(
        run_naive_baseline,
        sess.csv_path,
        req.query.strip(),
        col_names,
        sample_rows,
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


@app.post("/api/export/pdf")
async def export_pdf(req: ExportMarkdownRequest) -> Response:
    pdf_bytes = generate_audit_pdf(
        session_id=req.session_id,
        query=req.query,
        profile=req.profile or {},
        report=req.final_report or {},
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="bi_audit_{req.session_id}.pdf"'
        },
    )
