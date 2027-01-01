"""Provider-agnostic LLM router with structured output, JSON repair fallback, and telemetry."""

from __future__ import annotations

import json
import re
import time
from typing import Any, TypeVar

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, ValidationError

from backend.core.config import Settings, get_settings

T = TypeVar("T", bound=BaseModel)


class LLMCallResult(BaseModel):
    parsed: Any
    latency_ms: int
    tokens: dict[str, int]
    raw_text: str = ""


def build_chat_model(
    model_name: str,
    settings: Settings | None = None,
    temperature: float = 0.1,
) -> ChatOpenAI:
    """Create a provider-agnostic ChatOpenAI instance using OpenAI-compatible routing."""
    cfg = settings or get_settings()
    if not cfg.llm_api_key:
        raise ValueError(
            "LLM_API_KEY is not set. Configure .env with a valid API key for "
            f"provider '{cfg.llm_provider}'."
        )

    default_headers: dict[str, str] = {}
    if cfg.llm_provider == "openrouter":
        default_headers = {
            "HTTP-Referer": "https://github.com/autonomous-bi-guardrail",
            "X-Title": "Autonomous BI Guardrail",
        }

    return ChatOpenAI(
        model=model_name,
        api_key=cfg.llm_api_key,
        base_url=cfg.resolved_base_url(),
        temperature=temperature,
        max_tokens=4096,
        timeout=45.0,
        max_retries=1,
        default_headers=default_headers or None,
    )


def _extract_tokens(response_msg: Any) -> dict[str, int]:
    """Extract prompt and completion token counts from LangChain AIMessage metadata."""
    prompt_toks = 0
    completion_toks = 0

    usage = getattr(response_msg, "usage_metadata", None)
    if isinstance(usage, dict):
        prompt_toks = int(usage.get("input_tokens", 0) or 0)
        completion_toks = int(usage.get("output_tokens", 0) or 0)
    else:
        resp_meta = getattr(response_msg, "response_metadata", {}) or {}
        token_usage = resp_meta.get("token_usage", {}) or {}
        prompt_toks = int(token_usage.get("prompt_tokens", 0) or 0)
        completion_toks = int(token_usage.get("completion_tokens", 0) or 0)

    return {"prompt": prompt_toks, "completion": completion_toks}


def _strip_json_fences(text: str) -> str:
    cleaned = text.strip()
    match = re.search(r"```(?:json)?\s*(.*?)```", cleaned, re.DOTALL | re.IGNORECASE)
    if match:
        cleaned = match.group(1).strip()
    cleaned = cleaned.lstrip(":, \t\r\n")
    # Extract outermost JSON object if prose surrounds it
    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")
    if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
        return cleaned[first_brace : last_brace + 1]
    return cleaned


def invoke_structured_llm(
    model_name: str,
    schema: type[T],
    system_prompt: str,
    user_prompt: str,
    settings: Settings | None = None,
    temperature: float = 0.1,
) -> LLMCallResult:
    """Invoke LLM with strict Pydantic structured output, falling back to JSON + 1 repair retry."""
    start = time.perf_counter()
    llm = build_chat_model(model_name=model_name, settings=settings, temperature=temperature)
    total_prompt_tokens = 0
    total_completion_tokens = 0

    # Attempt 1: Native structured output with include_raw=True for token telemetry
    try:
        structured = llm.with_structured_output(schema, include_raw=True)
        out = structured.invoke(
            [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_prompt),
            ]
        )
        raw_msg = out.get("raw") if isinstance(out, dict) else None
        parsed = out.get("parsed") if isinstance(out, dict) else out
        if raw_msg is not None:
            toks = _extract_tokens(raw_msg)
            total_prompt_tokens += toks["prompt"]
            total_completion_tokens += toks["completion"]
        if isinstance(parsed, schema):
            elapsed = int((time.perf_counter() - start) * 1000)
            return LLMCallResult(
                parsed=parsed,
                latency_ms=elapsed,
                tokens={"prompt": total_prompt_tokens, "completion": total_completion_tokens},
            )
    except Exception:
        pass

    # Attempt 2: Direct JSON prompt + 1 repair retry if validation fails
    schema_json = json.dumps(schema.model_json_schema(), indent=2)
    json_sys = (
        f"{system_prompt}\n\n"
        "You MUST respond with ONLY a valid JSON object matching this JSON Schema:\n"
        f"{schema_json}"
    )
    raw_resp = llm.invoke(
        [
            SystemMessage(content=json_sys),
            HumanMessage(content=user_prompt),
        ]
    )
    toks = _extract_tokens(raw_resp)
    total_prompt_tokens += toks["prompt"]
    total_completion_tokens += toks["completion"]
    raw_text = str(raw_resp.content)

    try:
        candidate = json.loads(_strip_json_fences(raw_text))
        parsed = schema.model_validate(candidate)
        elapsed = int((time.perf_counter() - start) * 1000)
        return LLMCallResult(
            parsed=parsed,
            latency_ms=elapsed,
            tokens={"prompt": total_prompt_tokens, "completion": total_completion_tokens},
            raw_text=raw_text,
        )
    except (json.JSONDecodeError, ValidationError) as first_err:
        # Repair retry (once)
        repair_prompt = (
            "Your previous output failed JSON/schema validation.\n"
            f"Validation error: {first_err}\n\n"
            f"Previous output:\n{raw_text}\n\n"
            "Return ONLY a corrected valid JSON object matching the required schema."
        )
        repair_resp = llm.invoke(
            [
                SystemMessage(content=json_sys),
                HumanMessage(content=repair_prompt),
            ]
        )
        toks2 = _extract_tokens(repair_resp)
        total_prompt_tokens += toks2["prompt"]
        total_completion_tokens += toks2["completion"]
        repair_text = str(repair_resp.content)

        candidate2 = json.loads(_strip_json_fences(repair_text))
        parsed2 = schema.model_validate(candidate2)
        elapsed = int((time.perf_counter() - start) * 1000)
        return LLMCallResult(
            parsed=parsed2,
            latency_ms=elapsed,
            tokens={"prompt": total_prompt_tokens, "completion": total_completion_tokens},
            raw_text=repair_text,
        )
