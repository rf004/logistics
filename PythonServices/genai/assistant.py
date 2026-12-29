import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import httpx

from app.config.settings import get_settings
from app.database.mongo import mongo_manager
from app.utils.logger import get_logger
from genai.prompts import EXPLAIN_PROMPT, SYSTEM_PROMPT
from genai.tools import execute_allowlisted_tool, select_tools_for_query

logger = get_logger(__name__)

COLLECTION_AI_HISTORY = "ai_interaction_history"


class LLMProviderError(Exception):
    """Raised when the configured LLM provider fails, times out, or is rate-limited."""


async def call_gemini_llm(prompt: str, system_instruction: str = SYSTEM_PROMPT) -> str:
    """
    Call Google Gemini REST API using httpx with explicit timeout, rate-limit,
    and invalid-response handling. Never exposes API keys.
    """
    settings = get_settings()
    api_key = (settings.gemini_api_key or "").strip()
    if not api_key:
        raise LLMProviderError(
            "GEMINI_API_KEY is not configured in the Python service environment."
        )

    candidate_models = list(
        dict.fromkeys([settings.gemini_model, "gemini-2.0-flash", "gemini-1.5-flash"])
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1024},
    }

    resp = None
    for model_name in candidate_models:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent"
        )
        try:
            async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
                resp = await client.post(
                    url,
                    params={"key": api_key},
                    json=payload,
                )
        except httpx.TimeoutException:
            raise LLMProviderError("LLM provider request timed out.")
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"LLM provider network error: {exc}")

        if resp.status_code != 404:
            break

    if resp is None:
        raise LLMProviderError("No response from LLM provider.")
    if resp.status_code == 429:
        raise LLMProviderError("LLM provider rate limit exceeded (HTTP 429).")
    if resp.status_code >= 400:
        err_detail = ""
        try:
            err_detail = resp.json().get("error", {}).get("message", "")
        except Exception:
            pass
        detail_suffix = f": {err_detail}" if err_detail else ""
        raise LLMProviderError(f"LLM provider error (HTTP {resp.status_code}{detail_suffix}).")

    try:
        body = resp.json()
        candidates = body.get("candidates", [])
        if not candidates:
            raise ValueError("No candidates returned by Gemini API")
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts).strip()
        if not text:
            raise ValueError("Empty text in Gemini API response")
        return text
    except Exception as exc:
        raise LLMProviderError(f"Invalid response from LLM provider: {exc}")


async def answer_logistics_question(
    question: str,
    history: Optional[List[Dict[str, str]]] = None,
    prefetched_context: Optional[Dict[str, Any]] = None,
    requested_tools: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Answer a logistics question using allowlisted read-only backend tools + Gemini LLM.
    If GEMINI_API_KEY is missing or provider fails, returns a structured grounded
    notice without fabricating AI output.
    """
    tools_to_run = requested_tools or select_tools_for_query(question)
    context_data: Dict[str, Any] = {}
    for tool_name in tools_to_run:
        context_data[tool_name] = await execute_allowlisted_tool(
            tool_name, prefetched_context=prefetched_context
        )

    history_text = ""
    if history:
        recent = history[-6:]
        history_text = "\n".join(
            f"{m.get('role', 'user').upper()}: {m.get('content', '')}" for m in recent
        )

    prompt = (
        f"CONVERSATION HISTORY:\n{history_text}\n\n"
        f"LIVE APPLICATION CONTEXT (JSON):\n{json.dumps(context_data, default=str)[:14000]}\n\n"
        f"USER QUESTION:\n{question}"
    )

    llm_status = "ok"
    llm_error = None
    try:
        answer_text = await call_gemini_llm(prompt, system_instruction=SYSTEM_PROMPT)
    except LLMProviderError as exc:
        llm_status = "unavailable"
        llm_error = str(exc)
        answer_text = (
            f"AI generation is currently unavailable ({exc}). "
            "Below is the live grounded data retrieved from the authorized logistics APIs."
        )

    record = {
        "type": "chat",
        "question": question,
        "toolsUsed": tools_to_run,
        "llmStatus": llm_status,
        "llmError": llm_error,
        "answer": answer_text,
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    mongo_manager.insert_one(COLLECTION_AI_HISTORY, record)

    return {
        "answer": answer_text,
        "toolsUsed": tools_to_run,
        "groundedContext": context_data,
        "llmStatus": llm_status,
        "llmError": llm_error,
    }


async def explain_logistics_decision(
    question: str,
    plan_id: Optional[str] = None,
    prefetched_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Explain existing logistics engine decisions (never overrides engine)."""
    tools_to_run = ["get_farms", "get_critical_farms", "get_trucks", "get_warehouse_capacity"]
    context_data: Dict[str, Any] = {}
    for t in tools_to_run:
        context_data[t] = await execute_allowlisted_tool(
            t, prefetched_context=prefetched_context
        )

    if plan_id:
        tools_to_run.append("get_transport_plan_details")
        context_data["get_transport_plan_details"] = await execute_allowlisted_tool(
            "get_transport_plan_details",
            params={"planId": plan_id},
            prefetched_context=prefetched_context,
        )
    else:
        tools_to_run.append("get_transport_plans")
        context_data["get_transport_plans"] = await execute_allowlisted_tool(
            "get_transport_plans", prefetched_context=prefetched_context
        )

    prompt = (
        f"{EXPLAIN_PROMPT}\n\n"
        f"ENGINE CONTEXT (JSON):\n{json.dumps(context_data, default=str)[:14000]}\n\n"
        f"EXPLANATION REQUEST:\n{question}"
    )

    llm_status = "ok"
    llm_error = None
    try:
        explanation = await call_gemini_llm(prompt, system_instruction=SYSTEM_PROMPT)
    except LLMProviderError as exc:
        llm_status = "unavailable"
        llm_error = str(exc)
        explanation = (
            f"AI explanation is currently unavailable ({exc}). "
            "Review the grounded engine context returned alongside this response."
        )

    mongo_manager.insert_one(
        COLLECTION_AI_HISTORY,
        {
            "type": "explain",
            "question": question,
            "planId": plan_id,
            "toolsUsed": tools_to_run,
            "llmStatus": llm_status,
            "llmError": llm_error,
            "createdAt": datetime.now(timezone.utc).isoformat(),
        },
    )

    return {
        "explanation": explanation,
        "toolsUsed": tools_to_run,
        "groundedContext": context_data,
        "llmStatus": llm_status,
        "llmError": llm_error,
    }
