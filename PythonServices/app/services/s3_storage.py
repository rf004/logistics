from pathlib import Path
from typing import Optional
from app.config.settings import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

try:
    import boto3  # type: ignore[import-not-found]
    from botocore.exceptions import BotoCoreError, ClientError  # type: ignore[import-not-found]
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False
    BotoCoreError = Exception
    ClientError = Exception


class S3StorageService:
    """Abstraction for uploading datasets and ML model artifacts to AWS S3 with local fallback."""

    def __init__(self):
        self.settings = get_settings()

    def is_configured(self) -> bool:
        return bool(self.settings.aws_s3_bucket and BOTO3_AVAILABLE)

    def upload_file(self, local_path: Path, s3_key: str) -> dict:
        if not self.is_configured():
            return {
                "storage": "local",
                "localPath": str(local_path),
                "s3Key": None,
                "uploaded": False,
                "reason": "AWS_S3_BUCKET not configured or boto3 unavailable",
            }
        try:
            client = boto3.client("s3", region_name=self.settings.aws_region)
            client.upload_file(str(local_path), self.settings.aws_s3_bucket, s3_key)
            logger.info("Uploaded file to S3", extra={"extra_data": {"s3_key": s3_key}})
            return {
                "storage": "s3",
                "bucket": self.settings.aws_s3_bucket,
                "s3Key": s3_key,
                "localPath": str(local_path),
                "uploaded": True,
            }
        except (BotoCoreError, ClientError, Exception) as exc:
            logger.warning(f"S3 upload failed, retaining local copy: {exc}")
            return {
                "storage": "local",
                "localPath": str(local_path),
                "s3Key": s3_key,
                "uploaded": False,
                "reason": str(exc),
            }


s3_storage = S3StorageService()
