"""LangGraph stateful pipeline orchestrating Analyst, Sandbox, and 6-Trap Critic."""

from __future__ import annotations

import operator
import threading
import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from backend.agents.analyst import generate_analysis_code, synthesize_insight
from backend.agents.critic import audit_analysis
from backend.core.config import get_settings
from backend.pipeline.sandbox import execute_in_sandbox, sanitize_json

_CANCEL_LOCK = threading.Lock()
_CANCELLED_RUNS: set[str] = set()
_ACTIVE_SESSION_RUN: dict[str, str] = {}


class RunCancelledError(Exception):
    """Raised when an active analysis run is stopped by the user."""


def register_session_run(session_id: str, run_id: str) -> None:
    with _CANCEL_LOCK:
        prev = _ACTIVE_SESSION_RUN.get(session_id)
        if prev and prev != run_id:
            _CANCELLED_RUNS.add(prev)
        _ACTIVE_SESSION_RUN[session_id] = run_id
        _CANCELLED_RUNS.discard(run_id)


def mark_run_cancelled(run_id: str) -> None:
    if not run_id:
        return
    with _CANCEL_LOCK:
        _CANCELLED_RUNS.add(run_id)


def mark_session_cancelled(session_id: str) -> None:
    with _CANCEL_LOCK:
        run_id = _ACTIVE_SESSION_RUN.get(session_id)
        if run_id:
            _CANCELLED_RUNS.add(run_id)


def clear_session_cancelled(session_id: str) -> None:
    with _CANCEL_LOCK:
        run_id = _ACTIVE_SESSION_RUN.get(session_id)
        if run_id:
            _CANCELLED_RUNS.discard(run_id)


def is_run_cancelled(run_id: str) -> bool:
    if not run_id:
        return False
    with _CANCEL_LOCK:
        return run_id in _CANCELLED_RUNS


def is_session_cancelled(session_id: str) -> bool:
    with _CANCEL_LOCK:
        run_id = _ACTIVE_SESSION_RUN.get(session_id)
        return bool(run_id and run_id in _CANCELLED_RUNS)


def _check_cancelled(state: "AgentState") -> None:
    run_id = state.get("run_id", "")
    if run_id and is_run_cancelled(run_id):
        raise RunCancelledError("Analysis stopped by user.")


class TraceEvent(TypedDict):
    step_id: str
    node: str
    status: str
    title: str
    summary: str
    payload: dict[str, Any]
    latency_ms: int
    tokens: dict[str, int]
    timestamp: str


class AgentState(TypedDict):
    session_id: str
    run_id: str
    csv_path: str
    user_query: str
    profile_summary: dict[str, Any]
    sample_rows: list[dict[str, Any]]

    # Working loop state
    generated_code: str
    code_plan: str
    code_assumptions: list[str]
    sandbox_success: bool
    execution_error: str
    execution_stdout: str
    execution_output: dict[str, Any]
    chart_spec: dict[str, Any] | None
    draft_headline: str
    draft_insight: list[str]
    draft_action: str
    draft_caveats: list[str]

    # Before-vs-After snapshot (captured once after Iteration 1 succeeds)
    initial_snapshot: dict[str, Any] | None

    # Critic state
    critic_verdict: str
    critic_feedback: str
    triggered_traps: list[str]
    audit_checks_passed: list[str]
    all_traps_caught: Annotated[list[str], operator.add]

    # Separate retry counters
    exec_retry_count: int
    critic_retry_count: int

    # Final outputs & append-only trace
    verification_status: str
    final_report: dict[str, Any] | None
    trace_events: Annotated[list[TraceEvent], operator.add]


def _format_latency(latency_ms: int) -> str:
    """Format latency consistently in seconds across all backend outputs."""
    return f"{max(0, latency_ms) / 1000:.2f}s"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _make_event(
    node: str,
    status: str,
    title: str,
    summary: str,
    payload: dict[str, Any] | None = None,
    latency_ms: int = 0,
    tokens: dict[str, int] | None = None,
) -> TraceEvent:
    return TraceEvent(
        step_id=uuid.uuid4().hex[:8],
        node=node,
        status=status,
        title=title,
        summary=summary,
        payload=sanitize_json(payload or {}),
        latency_ms=latency_ms,
        tokens=tokens or {"prompt": 0, "completion": 0},
        timestamp=_now_iso(),
    )


def analyst_code_node(state: AgentState) -> dict[str, Any]:
    """Generate initial Pandas/SciPy code, repair traceback, or revise per Critic."""
    _check_cancelled(state)
    is_repair = bool(state.get("execution_error"))
    is_revision = bool(state.get("critic_feedback")) and not is_repair

    try:
        call_res = generate_analysis_code(
            user_query=state["user_query"],
            profile_summary=state["profile_summary"],
            sample_rows=state.get("sample_rows", []),
            execution_error=state.get("execution_error", ""),
            critic_feedback=state.get("critic_feedback", ""),
            previous_code=state.get("generated_code", ""),
        )
        parsed = call_res.parsed

        if is_repair:
            title = f"Analyst Repaired Code (Attempt {state.get('exec_retry_count', 0) + 1})"
        elif is_revision:
            title = f"Analyst Revised Code (Critic Cycle {state.get('critic_retry_count', 0)})"
        else:
            title = "Analyst Generated Draft #1 Code"

        ev = _make_event(
            node="analyst_code",
            status="success",
            title=title,
            summary=parsed.plan,
            payload={
                "plan": parsed.plan,
                "assumptions": parsed.assumptions,
                "python_code": parsed.python_code,
            },
            latency_ms=call_res.latency_ms,
            tokens=call_res.tokens,
        )
        return {
            "generated_code": parsed.python_code,
            "code_plan": parsed.plan,
            "code_assumptions": parsed.assumptions,
            "execution_error": "",
            "trace_events": [ev],
        }
    except Exception as exc:
        ev = _make_event(
            node="analyst_code",
            status="error",
            title="Analyst Code Generation Failed",
            summary=str(exc),
            payload={"error": str(exc)},
        )
        return {
            "generated_code": "",
            "execution_error": f"LLMCodeGenError: {exc}",
            "sandbox_success": False,
            "trace_events": [ev],
        }


def sandbox_execute_node(state: AgentState) -> dict[str, Any]:
    """Execute generated code in the AST-hardened multiprocessing sandbox."""
    _check_cancelled(state)
    settings = get_settings()
    code = state.get("generated_code", "")
    if not code:
        new_exec_retries = state.get("exec_retry_count", 0) + 1
        return {
            "sandbox_success": False,
            "execution_error": state.get("execution_error") or "No code generated.",
            "exec_retry_count": new_exec_retries,
            "trace_events": [
                _make_event(
                    node="sandbox",
                    status="error",
                    title="Sandbox Skipped (No Code)",
                    summary="Analyst did not produce executable code.",
                )
            ],
        }

    sb_res = execute_in_sandbox(
        code=code,
        csv_path=state["csv_path"],
        timeout=settings.sandbox_timeout_seconds,
    )

    if sb_res.success:
        chart_spec = sb_res.result.get("chart")
        ev = _make_event(
            node="sandbox",
            status="success",
            title="Sandbox Execution Succeeded",
            summary=f"Executed cleanly in {_format_latency(sb_res.latency_ms)}.",
            payload={
                "metrics": sb_res.result.get("metrics", {}),
                "stdout": sb_res.stdout,
                "table_rows": len(sb_res.result.get("table", []) or []),
            },
            latency_ms=sb_res.latency_ms,
        )
        return {
            "sandbox_success": True,
            "execution_error": "",
            "execution_stdout": sb_res.stdout,
            "execution_output": sb_res.result,
            "chart_spec": chart_spec if isinstance(chart_spec, dict) else None,
            "trace_events": [ev],
        }

    new_exec_retries = state.get("exec_retry_count", 0) + 1
    err_detail = f"{sb_res.error_type}: {sb_res.error_message}\n{sb_res.traceback or ''}".strip()
    ev = _make_event(
        node="sandbox",
        status="error",
        title=f"Sandbox Failed ({sb_res.error_type})",
        summary=sb_res.error_message or "Execution failed.",
        payload={"traceback": sb_res.traceback, "stdout": sb_res.stdout},
        latency_ms=sb_res.latency_ms,
    )
    return {
        "sandbox_success": False,
        "execution_error": err_detail,
        "exec_retry_count": new_exec_retries,
        "trace_events": [ev],
    }


def analyst_synthesize_node(state: AgentState) -> dict[str, Any]:
    """Synthesize natural-language insight from verified sandbox output."""
    _check_cancelled(state)
    try:
        call_res = synthesize_insight(
            user_query=state["user_query"],
            profile_summary=state["profile_summary"],
            execution_output=state.get("execution_output", {}),
            stdout=state.get("execution_stdout", ""),
            critic_feedback=state.get("critic_feedback", ""),
        )
        parsed = call_res.parsed

        # Capture Draft #1 snapshot once (before Critic potentially rejects)
        initial_snap = state.get("initial_snapshot")
        if initial_snap is None:
            initial_snap = {
                "headline": parsed.headline,
                "insight": parsed.draft_insight,
                "recommended_action": parsed.recommended_action,
                "metrics": state.get("execution_output", {}).get("metrics", {}),
                "code": state.get("generated_code", ""),
            }

        ev = _make_event(
            node="analyst_insight",
            status="success",
            title="Analyst Synthesized Findings",
            summary=parsed.headline,
            payload={
                "headline": parsed.headline,
                "draft_insight": parsed.draft_insight,
                "recommended_action": parsed.recommended_action,
                "caveats": parsed.caveats,
            },
            latency_ms=call_res.latency_ms,
            tokens=call_res.tokens,
        )
        return {
            "draft_headline": parsed.headline,
            "draft_insight": parsed.draft_insight,
            "draft_action": parsed.recommended_action,
            "draft_caveats": parsed.caveats,
            "initial_snapshot": initial_snap,
            "trace_events": [ev],
        }
    except Exception as exc:
        ev = _make_event(
            node="analyst_insight",
            status="error",
            title="Insight Synthesis Failed",
            summary=str(exc),
            payload={"error": str(exc)},
        )
        return {
            "draft_headline": "Analysis executed, but insight synthesis encountered an error.",
            "draft_insight": [str(exc)],
            "draft_action": "Review computed table and metrics directly.",
            "draft_caveats": [],
            "trace_events": [ev],
        }


def critic_audit_node(state: AgentState) -> dict[str, Any]:
    """Agent 3: Adversarial 6-Trap Statistical & Business-Logic Audit."""
    _check_cancelled(state)
    settings = get_settings()
    current_critic_count = state.get("critic_retry_count", 0)

    try:
        call_res = audit_analysis(
            user_query=state["user_query"],
            profile_summary=state["profile_summary"],
            generated_code=state.get("generated_code", ""),
            execution_output=state.get("execution_output", {}),
            draft_headline=state.get("draft_headline", ""),
            draft_insight=state.get("draft_insight", []),
            draft_action=state.get("draft_action", ""),
            critic_retry_count=current_critic_count,
            settings=settings,
        )
        verdict_obj = call_res.parsed

        if verdict_obj.verdict == "APPROVE":
            ev = _make_event(
                node="critic",
                status="approved",
                title="Critic Approved Analysis",
                summary=verdict_obj.flaw_explanation,
                payload={
                    "verdict": "APPROVE",
                    "severity": verdict_obj.severity,
                    "audit_checks_passed": verdict_obj.audit_checks_passed,
                },
                latency_ms=call_res.latency_ms,
                tokens=call_res.tokens,
            )
            return {
                "critic_verdict": "APPROVE",
                "critic_feedback": "",
                "triggered_traps": [],
                "audit_checks_passed": verdict_obj.audit_checks_passed,
                "trace_events": [ev],
            }

        # REJECT
        new_critic_count = current_critic_count + 1
        feedback_text = (
            f"Triggered Traps: {', '.join(verdict_obj.triggered_traps)}\n"
            f"Flaw: {verdict_obj.flaw_explanation}\n"
            f"Required Python Check: {verdict_obj.required_python_check}"
        )
        ev = _make_event(
            node="critic",
            status="rejected",
            title=f"Critic Rejected Draft #{current_critic_count + 1}",
            summary=verdict_obj.flaw_explanation,
            payload={
                "verdict": "REJECT",
                "severity": verdict_obj.severity,
                "triggered_traps": verdict_obj.triggered_traps,
                "required_python_check": verdict_obj.required_python_check,
            },
            latency_ms=call_res.latency_ms,
            tokens=call_res.tokens,
        )
        return {
            "critic_verdict": "REJECT",
            "critic_feedback": feedback_text,
            "triggered_traps": verdict_obj.triggered_traps,
            "all_traps_caught": verdict_obj.triggered_traps,
            "critic_retry_count": new_critic_count,
            # Reset execution retry budget for the next Critic revision cycle
            "exec_retry_count": 0,
            "trace_events": [ev],
        }
    except Exception as exc:
        ev = _make_event(
            node="critic",
            status="warning",
            title="Critic Audit Fallback",
            summary=f"Critic failed ({exc}); proceeding with caveats.",
            payload={"error": str(exc)},
        )
        return {
            "critic_verdict": "APPROVE",
            "critic_feedback": f"Critic encountered an error: {exc}",
            "triggered_traps": [],
            "trace_events": [ev],
        }


def finalize_node(state: AgentState) -> dict[str, Any]:
    """Assemble final verified report and verification status badge."""
    traps_caught = list(dict.fromkeys(state.get("all_traps_caught", [])))
    critic_retries = state.get("critic_retry_count", 0)

    exec_out = state.get("execution_output", {}) or {}
    is_out_of_scope = bool(exec_out.get("out_of_scope")) or (
        bool(state.get("sandbox_success"))
        and not exec_out.get("metrics")
        and not exec_out.get("statistical_tests")
        and not state.get("chart_spec")
        and len(exec_out.get("table") or []) <= 1
        and not (state.get("audit_checks_passed") or [])
        and not traps_caught
    )

    if not state.get("sandbox_success"):
        status = "failed"
        status_label = "Execution Failed"
    elif is_out_of_scope:
        status = "out_of_scope"
        status_label = "Out of Scope (No Data Match)"
    elif state.get("critic_verdict") == "APPROVE" and critic_retries == 0 and not traps_caught:
        status = "verified_first_pass"
        status_label = "Verified (1st Pass)"
    elif state.get("critic_verdict") == "APPROVE" and (critic_retries > 0 or traps_caught):
        status = "revised_after_critic"
        status_label = "Revised after Critic Catch"
    else:
        status = "completed_with_caveats"
        status_label = "Completed with Caveats"
    if status == "failed":
        raw_err = (state.get("execution_error") or "Sandbox execution failed.").strip()
        err_lines = [ln.strip() for ln in raw_err.splitlines() if ln.strip()]
        first_line = err_lines[0] if err_lines else "Execution failed"
        failing_line = next(
            (ln for ln in err_lines if ln.startswith("Failing sandbox line")),
            "",
        )
        attempts = max(1, int(state.get("exec_retry_count", 0) or 0))
        headline = f"Sandbox execution failed after {attempts} attempt(s): {first_line}"
        insight = [f"Error: {first_line}"]
        if failing_line:
            insight.append(failing_line)
        insight.append(
            "Guardrail refused to publish unverified numbers because sandbox code execution failed."
        )
        recommended_action = (
            "Click Run Audit to retry, or expand the Live Agent Trace on the right to inspect the sandbox traceback."
        )
    else:
        headline = state.get("draft_headline") or "Analysis completed"
        insight = state.get("draft_insight", [])
        recommended_action = state.get("draft_action", "")

    final_report = {
        "verification_status": status,
        "status_label": status_label,
        "headline": headline,
        "insight": insight,
        "recommended_action": recommended_action,
        "caveats": state.get("draft_caveats", []),
        "metrics": exec_out.get("metrics", {}),
        "table": exec_out.get("table", []),
        "statistical_tests": exec_out.get("statistical_tests", []),
        "chart_spec": state.get("chart_spec"),
        "final_code": state.get("generated_code", ""),
        "traps_caught": traps_caught,
        "audit_checks_passed": state.get("audit_checks_passed", []),
        "remaining_critic_warning": (
            state.get("critic_feedback", "") if status == "completed_with_caveats" else ""
        ),
        "exec_retries_used": state.get("exec_retry_count", 0),
        "critic_iterations": critic_retries,
    }

    ev = _make_event(
        node="finalize",
        status="success" if status != "failed" else "error",
        title=f"Finalized: {status_label}",
        summary=(
            f"Traps caught: {', '.join(traps_caught)}"
            if traps_caught
            else "No statistical traps triggered."
        ),
        payload={"verification_status": status, "traps_caught": traps_caught},
    )
    return {
        "verification_status": status,
        "final_report": sanitize_json(final_report),
        "trace_events": [ev],
    }


def _route_after_sandbox(state: AgentState) -> str:
    settings = get_settings()
    if state.get("sandbox_success"):
        return "analyst_synthesize_node"
    if state.get("exec_retry_count", 0) < settings.max_execution_retries:
        return "analyst_code_node"
    return "finalize_node"


def _route_after_critic(state: AgentState) -> str:
    settings = get_settings()
    if state.get("critic_verdict") == "APPROVE":
        return "finalize_node"
    if state.get("critic_retry_count", 0) < settings.max_critic_retries:
        return "analyst_code_node"
    return "finalize_node"


def build_guardrail_graph():
    """Build and compile the LangGraph StateGraph."""
    builder = StateGraph(AgentState)
    builder.add_node("analyst_code_node", analyst_code_node)
    builder.add_node("sandbox_execute_node", sandbox_execute_node)
    builder.add_node("analyst_synthesize_node", analyst_synthesize_node)
    builder.add_node("critic_audit_node", critic_audit_node)
    builder.add_node("finalize_node", finalize_node)

    builder.add_edge(START, "analyst_code_node")
    builder.add_edge("analyst_code_node", "sandbox_execute_node")
    builder.add_conditional_edges(
        "sandbox_execute_node",
        _route_after_sandbox,
        {
            "analyst_code_node": "analyst_code_node",
            "analyst_synthesize_node": "analyst_synthesize_node",
            "finalize_node": "finalize_node",
        },
    )
    builder.add_edge("analyst_synthesize_node", "critic_audit_node")
    builder.add_conditional_edges(
        "critic_audit_node",
        _route_after_critic,
        {
            "analyst_code_node": "analyst_code_node",
            "finalize_node": "finalize_node",
        },
    )
    builder.add_edge("finalize_node", END)
    return builder.compile()


def create_initial_state(
    session_id: str,
    csv_path: str,
    user_query: str,
    profile_summary: dict[str, Any],
    sample_rows: list[dict[str, Any]],
    run_id: str = "",
) -> AgentState:
    return AgentState(
        session_id=session_id,
        run_id=run_id or uuid.uuid4().hex[:12],
        csv_path=csv_path,
        user_query=user_query,
        profile_summary=profile_summary,
        sample_rows=sample_rows,
        generated_code="",
        code_plan="",
        code_assumptions=[],
        sandbox_success=False,
        execution_error="",
        execution_stdout="",
        execution_output={},
        chart_spec=None,
        draft_headline="",
        draft_insight=[],
        draft_action="",
        draft_caveats=[],
        initial_snapshot=None,
        critic_verdict="",
        critic_feedback="",
        triggered_traps=[],
        audit_checks_passed=[],
        all_traps_caught=[],
        exec_retry_count=0,
        critic_retry_count=0,
        verification_status="",
        final_report=None,
        trace_events=[],
    )


def run_guardrail(
    session_id: str,
    csv_path: str,
    user_query: str,
    profile_summary: dict[str, Any],
    sample_rows: list[dict[str, Any]],
) -> AgentState:
    """Synchronous execution helper for CLI & benchmark evaluation."""
    graph = build_guardrail_graph()
    initial = create_initial_state(
        session_id=session_id,
        csv_path=csv_path,
        user_query=user_query,
        profile_summary=profile_summary,
        sample_rows=sample_rows,
    )
    return graph.invoke(initial)
