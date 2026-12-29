import io
from pathlib import Path
from typing import Tuple
import pandas as pd
from app.config.settings import get_settings
from app.services.s3_storage import s3_storage


class ExtractionError(ValueError):
    """Raised when CSV extraction fails validation."""


def extract_csv_bytes(
    file_bytes: bytes, filename: str, dataset_id: str
) -> Tuple[pd.DataFrame, dict]:
    """
    Validate file extension/size, persist raw CSV, and parse into a Pandas DataFrame.
    """
    settings = get_settings()
    if not filename or not filename.lower().endswith(".csv"):
        raise ExtractionError("Only .csv files are supported.")

    if not file_bytes or len(file_bytes) == 0:
        raise ExtractionError("Uploaded CSV file is empty.")

    if len(file_bytes) > settings.max_csv_size_bytes:
        raise ExtractionError(
            f"File size exceeds limit of {settings.max_csv_size_bytes // (1024 * 1024)} MB."
        )

    raw_dir = settings.datasets_dir / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    raw_path = raw_dir / f"{dataset_id}_{Path(filename).name}"
    raw_path.write_bytes(file_bytes)

    s3_info = s3_storage.upload_file(raw_path, f"datasets/raw/{raw_path.name}")

    try:
        df = pd.read_csv(io.BytesIO(file_bytes))
    except pd.errors.EmptyDataError:
        raise ExtractionError("CSV file contains no data or headers.")
    except Exception as exc:
        raise ExtractionError(f"Failed to parse CSV: {exc}")

    if df.empty and len(df.columns) == 0:
        raise ExtractionError("CSV file has no columns or rows.")

    # Normalize column names early for consistent downstream checks
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    return df, {
        "rawPath": str(raw_path),
        "fileSizeBytes": len(file_bytes),
        "s3": s3_info,
    }
