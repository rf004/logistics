import json
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.database.mongo import mongo_manager
from genai.assistant import COLLECTION_AI_HISTORY, LLMProviderError, call_gemini_llm
from genai.prompts import REPORT_PROMPT, SYSTEM_PROMPT
from genai.tools import execute_allowlisted_tool

REPORT_TOOL_MAP = {
    "daily_logistics": [
        "get_logistics_analytics",
        "get_critical_farms",
        "get_trucks",
        "get_warehouse_capacity",
        "get_transport_plans",
    ],
    "critical_produce": ["get_critical_farms", "get_farms"],
    "truck_utilization": ["get_trucks", "get_transport_plans"],
    "warehouse_capacity": ["get_warehouse_capacity", "get_farms"],
    "transport_plan_summary": ["get_transport_plans", "get_trucks", "get_warehouse_capacity"],
    "bottleneck_report": [
        "get_logistics_analytics",
        "get_critical_farms",
        "get_trucks",
        "get_warehouse_capacity",
        "get_roads",
    ],
}


async def generate_operational_report(
    report_type: str = "daily_logistics",
    prefetched_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    if report_type not in REPORT_TOOL_MAP:
        raise ValueError(
            f"Unsupported reportType '{report_type}'. Allowed: {list(REPORT_TOOL_MAP.keys())}"
        )

    tools_to_run = REPORT_TOOL_MAP[report_type]
    context_data: Dict[str, Any] = {}
    for tool_name in tools_to_run:
        context_data[tool_name] = await execute_allowlisted_tool(
            tool_name, prefetched_context=prefetched_context
        )

    prompt = (
        f"{REPORT_PROMPT}\n\n"
        f"REPORT TYPE: {report_type}\n"
        f"LIVE APPLICATION CONTEXT (JSON):\n{json.dumps(context_data, default=str)[:14000]}"
    )

    llm_status = "ok"
    llm_error = None
    try:
        report_markdown = await call_gemini_llm(prompt, system_instruction=SYSTEM_PROMPT)
    except LLMProviderError as exc:
        llm_status = "unavailable"
        llm_error = str(exc)
        report_markdown = (
            f"AI report narrative is currently unavailable ({exc}). "
            "Use the structured metrics in `groundedContext` below."
        )

    generated_at = datetime.now(timezone.utc).isoformat()
    mongo_manager.insert_one(
        COLLECTION_AI_HISTORY,
        {
            "type": "report",
            "reportType": report_type,
            "toolsUsed": tools_to_run,
            "llmStatus": llm_status,
            "llmError": llm_error,
            "createdAt": generated_at,
        },
    )

    return {
        "reportType": report_type,
        "report": report_markdown,
        "toolsUsed": tools_to_run,
        "groundedContext": context_data,
        "llmStatus": llm_status,
        "llmError": llm_error,
        "generatedAt": generated_at,
    }
