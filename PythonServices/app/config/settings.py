import os
from functools import lru_cache
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


class Settings(BaseModel):
    app_name: str = "Agriculture Logistics Python AI & Data Service"
    app_version: str = "1.0.0"
    port: int = int(os.getenv("PORT", "8000"))
    environment: str = os.getenv("ENVIRONMENT", "development")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")

    # Internal auth
    internal_service_api_key: str = os.getenv(
        "INTERNAL_SERVICE_API_KEY", "dev-internal-service-key-change-in-production"
    )

    # Node backend URL
    node_backend_url: str = os.getenv("NODE_BACKEND_URL", "http://localhost:5000")

    # MongoDB
    mongodb_uri: str = os.getenv("MONGODB_URI", "")
    mongodb_db_name: str = os.getenv("MONGODB_DB_NAME", "agriculture_logistics")

    # Gemini / LLM
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
    llm_timeout_seconds: float = float(os.getenv("LLM_TIMEOUT_SECONDS", "25"))

    # AWS S3
    aws_region: str = os.getenv("AWS_REGION", "ap-south-1")
    aws_s3_bucket: str = os.getenv("AWS_S3_BUCKET", "")

    # Logging
    enable_json_logs: bool = os.getenv("ENABLE_JSON_LOGS", "true").lower() == "true"

    # Paths
    base_dir: Path = BASE_DIR
    datasets_dir: Path = BASE_DIR / "datasets"
    artifacts_dir: Path = BASE_DIR / "artifacts"

    # ETL limits
    max_csv_size_bytes: int = 10 * 1024 * 1024  # 10 MB


@lru_cache()
def get_settings() -> Settings:
    settings = Settings()
    settings.datasets_dir.mkdir(parents=True, exist_ok=True)
    settings.artifacts_dir.mkdir(parents=True, exist_ok=True)
    return settings
