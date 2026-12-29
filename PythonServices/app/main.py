from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config.settings import get_settings
from app.database.mongo import mongo_manager
from app.api.health import router as health_router
from app.api.etl import router as etl_router
from app.api.ml import router as ml_router
from app.api.ai import router as ai_router
from app.utils.logger import get_logger

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Python AI & Data Service")
    mongo_manager.connect()
    yield
    mongo_manager.close()
    logger.info("Shutting down Python AI & Data Service")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="ETL, Machine Learning, and Generative AI microservice for Agriculture Logistics Optimization System",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.error(f"Unhandled error on {request.url.path}: {exc}", exc_info=True)
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": "Internal Python service error",
                "detail": str(exc) if settings.environment == "development" else None,
            },
        )

    app.include_router(health_router)
    app.include_router(etl_router)
    app.include_router(ml_router)
    app.include_router(ai_router)
    return app


app = create_app()
