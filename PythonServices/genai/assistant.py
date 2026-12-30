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

    model_names = list(
        dict.fromkeys(
            [
                (settings.gemini_model or "gemini-3.8-flash").strip(),
                "gemini-3.5-flash-lite",
                "gemini-flash-lite-latest",
            ]
        )
    )
    payload = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1024},
    }

    resp = None
    model_timeout = settings.llm_timeout_seconds / len(model_names)
    for model_index, model_name in enumerate(model_names):
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent"
        )
        try:
            async with httpx.AsyncClient(timeout=model_timeout) as client:
                resp = await client.post(
                    url,
                    params={"key": api_key},
                    json=payload,
                )
        except httpx.TimeoutException:
            if model_index < len(model_names) - 1:
                logger.warning(
                    "Gemini model timed out; trying fallback",
                    extra={"extra_data": {"model": model_name}},
                )
                continue
            raise LLMProviderError("LLM provider request timed out.")
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"LLM provider network error: {exc}")

        if resp.status_code not in {429, 503}:
            break
        logger.warning(
            "Gemini model temporarily unavailable; trying fallback",
            extra={"extra_data": {"model": model_name, "status_code": resp.status_code}},
        )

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


def _format_critical_produce_summary(farms: List[Dict[str, Any]]) -> List[str]:
    grouped: Dict[str, Dict[str, Any]] = {}
    total_quantity = 0
    quantity_records = 0

    for farm in farms:
        product = str(farm.get("productName") or farm.get("name") or "Unspecified produce").strip()
        key = product.casefold()
        summary = grouped.setdefault(
            key,
            {"product": product, "batches": 0, "quantity": 0, "urgency": {}},
        )
        summary["batches"] += 1

        quantity = farm.get("quantity")
        if isinstance(quantity, (int, float)):
            summary["quantity"] += quantity
            total_quantity += quantity
            quantity_records += 1

        urgency = str(farm.get("urgencyLevel") or "Unspecified").upper()
        summary["urgency"][urgency] = summary["urgency"].get(urgency, 0) + 1

    lines = [
        "",
        "### Critical produce summary",
        f"**{len(farms)} high/critical batches across {len(grouped)} produce types**",
    ]
    if quantity_records:
        quantity_label = "Total" if quantity_records == len(farms) else "Known total"
        lines.append(f"**{quantity_label} produce quantity: {total_quantity:,} kg**")

    for summary in sorted(grouped.values(), key=lambda item: item["quantity"], reverse=True):
        batch_label = "batch" if summary["batches"] == 1 else "batches"
        details = [f"{summary['batches']} {batch_label}"]
        if summary["quantity"]:
            details.append(f"{summary['quantity']:,} kg")
        for urgency in ("CRITICAL", "HIGH"):
            count = summary["urgency"].get(urgency, 0)
            if count:
                details.append(f"{count} {urgency.lower()}")
        lines.append(f"• **{summary['product']}** — " + " · ".join(details))

    return lines


def _format_grounded_fallback(context_data: Dict[str, Any], question: str = "") -> str:
    """Provide a readable snapshot from retrieved data when Gemini is unavailable."""
    lines = [
        "## Live logistics snapshot",
        "AI summary unavailable; showing the latest data retrieved from your system:",
    ]
    normalized_question = question.lower()
    summarize_critical_produce = (
        any(term in normalized_question for term in ("summary", "summarize", "overview"))
        and any(term in normalized_question for term in ("critical", "urgent", "urgency"))
        and any(term in normalized_question for term in ("produce", "crop", "farm"))
    )

    for tool_name, result in context_data.items():
        if isinstance(result, dict) and "_error" in result:
            lines.extend(["", f"Unable to load {tool_name}: {result['_error']}"])
            continue

        if not isinstance(result, list):
            continue

        if (
            tool_name == "get_farms"
            and summarize_critical_produce
            and isinstance(context_data.get("get_critical_farms"), list)
        ):
            continue

        if tool_name == "get_trucks":
            available = [truck for truck in result if truck.get("available") is True]
            lines.extend(
                [
                    "",
                    "### Fleet availability",
                    f"**{len(available)} of {len(result)} trucks available**",
                ]
            )
            for truck in available[:8]:
                capacity = truck.get("capacity", "unknown")
                lines.append(
                    f"• {truck.get('name', 'Unnamed truck')} — "
                    f"{capacity:,} kg capacity"
                    if isinstance(capacity, (int, float))
                    else f"• {truck.get('name', 'Unnamed truck')} — {capacity} kg capacity"
                )
        elif tool_name in {"get_farms", "get_critical_farms"}:
            if tool_name == "get_critical_farms" and summarize_critical_produce:
                lines.extend(_format_critical_produce_summary(result))
                continue

            label = "farms" if tool_name == "get_farms" else "high/critical urgency farms"
            lines.extend(["", f"### {label.capitalize()}", f"**{len(result)} records**"])
            for farm in result[:8]:
                name = farm.get("name") or farm.get("productName") or "Unnamed farm"
                product = farm.get("productName")
                quantity = farm.get("quantity")
                level = farm.get("urgencyLevel")
                details = [
                    str(value)
                    for value in (
                        product,
                        f"{quantity:,} kg"
                        if isinstance(quantity, (int, float))
                        else f"{quantity} kg"
                        if quantity is not None
                        else None,
                        level,
                    )
                    if value
                ]
                lines.append(f"• {name}" + (f" — {', '.join(details)}" if details else ""))
        elif tool_name == "get_warehouse_capacity":
            lines.extend(["", "### Warehouse capacity", f"**{len(result)} warehouses**"])
            for warehouse in result[:8]:
                available_storage = warehouse.get("availableStorage", "unknown")
                capacity = warehouse.get("capacity", "unknown")
                if isinstance(available_storage, (int, float)):
                    available_storage = f"{available_storage:,}"
                if isinstance(capacity, (int, float)):
                    capacity = f"{capacity:,}"
                lines.append(
                    f"• {warehouse.get('name', 'Unnamed warehouse')} — "
                    f"{available_storage} kg available of {capacity} kg"
                )
        elif tool_name == "get_transport_plans":
            lines.extend(["", "### Transport plans", f"**{len(result)} plans**"])

        if not result:
            lines.extend(["", f"{tool_name}: no records found"])

    return "\n".join(lines)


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
        answer_text = _format_grounded_fallback(context_data, question)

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
