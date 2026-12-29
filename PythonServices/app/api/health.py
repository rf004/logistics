from datetime import datetime, timezone
from fastapi import APIRouter
from app.config.settings import get_settings
from app.database.mongo import mongo_manager

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check():
    settings = get_settings()
    db_status = mongo_manager.status()
    return {
        "success": True,
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "database": db_status,
        "geminiConfigured": bool(settings.gemini_api_key),
        "s3Configured": bool(settings.aws_s3_bucket),
    }
