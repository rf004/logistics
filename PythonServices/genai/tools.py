from typing import Any, Dict, List, Optional
import httpx
from app.config.settings import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

ALLOWED_TOOLS = {
    "get_farms",
    "get_critical_farms",
    "get_trucks",
    "get_warehouse_capacity",
    "get_roads",
    "get_transport_plans",
    "get_transport_plan_details",
    "get_logistics_analytics",
}


class ToolAuthorizationError(PermissionError):
    """Raised when an unapproved tool or operation is requested."""


async def _fetch_node_api(path: str, timeout: float = 8.0) -> Any:
    settings = get_settings()
    url = f"{settings.node_backend_url.rstrip('/')}{path}"
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            payload = resp.json()
            return payload.get("data", payload)
    except httpx.HTTPError as exc:
        logger.warning(f"Failed to fetch Node backend {url}: {exc}")
        return {"_error": f"Backend endpoint {path} unavailable: {exc}"}


async def execute_allowlisted_tool(
    tool_name: str,
    params: Optional[Dict[str, Any]] = None,
    prefetched_context: Optional[Dict[str, Any]] = None,
) -> Any:
    """
    Execute only strictly allowlisted read-only logistics tools.
    Never executes arbitrary MongoDB queries or shell commands.
    """
    if tool_name not in ALLOWED_TOOLS:
        raise ToolAuthorizationError(
            f"Tool '{tool_name}' is not in the allowlist of permitted read-only operations."
        )

    params = params or {}
    ctx = prefetched_context or {}

    if tool_name == "get_farms":
        return ctx["farms"] if "farms" in ctx else await _fetch_node_api("/api/farms")

    if tool_name == "get_critical_farms":
        urgency_list = (
            ctx["urgency"] if "urgency" in ctx else await _fetch_node_api("/api/urgency/farms")
        )
        if isinstance(urgency_list, list):
            return [
                u for u in urgency_list if u.get("urgencyLevel") in {"CRITICAL", "HIGH"}
            ]
        return urgency_list

    if tool_name == "get_trucks":
        return ctx["trucks"] if "trucks" in ctx else await _fetch_node_api("/api/trucks")

    if tool_name == "get_warehouse_capacity":
        return (
            ctx["warehouses"]
            if "warehouses" in ctx
            else await _fetch_node_api("/api/warehouses")
        )

    if tool_name == "get_roads":
        return ctx["roads"] if "roads" in ctx else await _fetch_node_api("/api/roads")

    if tool_name == "get_transport_plans":
        return (
            ctx["transportPlans"]
            if "transportPlans" in ctx
            else await _fetch_node_api("/api/transport-plans")
        )

    if tool_name == "get_transport_plan_details":
        plan_id = str(params.get("planId", "")).strip()
        if not plan_id:
            return {"_error": "planId is required for get_transport_plan_details"}
        if "transportPlan" in ctx:
            return ctx["transportPlan"]
        return await _fetch_node_api(f"/api/transport-plans/{plan_id}")

    if tool_name == "get_logistics_analytics":
        farms = ctx.get("farms") or await _fetch_node_api("/api/farms")
        trucks = ctx.get("trucks") or await _fetch_node_api("/api/trucks")
        warehouses = ctx.get("warehouses") or await _fetch_node_api("/api/warehouses")
        urgency = ctx.get("urgency") or await _fetch_node_api("/api/urgency/farms")
        plans = ctx.get("transportPlans") or await _fetch_node_api("/api/transport-plans")
        return {
            "totalFarms": len(farms) if isinstance(farms, list) else 0,
            "criticalOrHighUrgencyFarms": (
                len([u for u in urgency if u.get("urgencyLevel") in {"CRITICAL", "HIGH"}])
                if isinstance(urgency, list)
                else 0
            ),
            "totalTrucks": len(trucks) if isinstance(trucks, list) else 0,
            "availableTrucks": (
                len([t for t in trucks if t.get("available") is True])
                if isinstance(trucks, list)
                else 0
            ),
            "totalWarehouses": len(warehouses) if isinstance(warehouses, list) else 0,
            "totalTransportPlans": len(plans) if isinstance(plans, list) else 0,
        }


def select_tools_for_query(question: str) -> List[str]:
    """Deterministically route user question to relevant allowlisted read-only tools."""
    q = question.lower()
    selected = []
    if any(k in q for k in ["farm", "crop", "produce", "harvest", "priorit", "critical", "urgen"]):
        selected.extend(["get_farms", "get_critical_farms"])
    if any(k in q for k in ["truck", "fleet", "vehicle", "capacity", "assign"]):
        selected.append("get_trucks")
    if any(k in q for k in ["warehouse", "storage", "space"]):
        selected.append("get_warehouse_capacity")
    if any(k in q for k in ["road", "route", "dijkstra", "path", "plan", "pickup"]):
        selected.extend(["get_transport_plans", "get_roads"])
    if any(k in q for k in ["summary", "overview", "report", "status", "analytics", "bottleneck"]):
        selected.append("get_logistics_analytics")

    if not selected:
        selected = ["get_logistics_analytics", "get_critical_farms", "get_trucks"]

    # Deduplicate preserving order
    return list(dict.fromkeys(selected))
