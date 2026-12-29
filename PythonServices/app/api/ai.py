from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import verify_internal_api_key
from app.database.mongo import mongo_manager
from genai.assistant import (
    COLLECTION_AI_HISTORY,
    answer_logistics_question,
    explain_logistics_decision,
)
from genai.report_generator import generate_operational_report
from genai.tools import ToolAuthorizationError

router = APIRouter(prefix="/api/ai", tags=["Generative AI Assistant"])


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2)
    history: Optional[List[ChatMessage]] = None
    context: Optional[Dict[str, Any]] = None
    requestedTools: Optional[List[str]] = None


class ExplainRequest(BaseModel):
    question: str = Field(..., min_length=2)
    planId: Optional[str] = None
    context: Optional[Dict[str, Any]] = None


class ReportRequest(BaseModel):
    reportType: str = Field(default="daily_logistics")
    context: Optional[Dict[str, Any]] = None


@router.post("/chat", dependencies=[Depends(verify_internal_api_key)])
async def ai_chat(req: ChatRequest):
    try:
        hist = [m.model_dump() for m in req.history] if req.history else None
        result = await answer_logistics_question(
            question=req.question,
            history=hist,
            prefetched_context=req.context,
            requested_tools=req.requestedTools,
        )
        return {"success": True, "data": result}
    except ToolAuthorizationError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))


@router.post("/explain", dependencies=[Depends(verify_internal_api_key)])
async def ai_explain(req: ExplainRequest):
    result = await explain_logistics_decision(
        question=req.question,
        plan_id=req.planId,
        prefetched_context=req.context,
    )
    return {"success": True, "data": result}


@router.post("/reports", dependencies=[Depends(verify_internal_api_key)])
async def ai_reports(req: ReportRequest):
    try:
        result = await generate_operational_report(
            report_type=req.reportType,
            prefetched_context=req.context,
        )
        return {"success": True, "data": result}
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/history", dependencies=[Depends(verify_internal_api_key)])
async def ai_history(limit: int = 20):
    items = mongo_manager.find_recent(COLLECTION_AI_HISTORY, limit=min(max(limit, 1), 100))
    return {"success": True, "data": items}
