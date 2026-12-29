import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List
import numpy as np
import pandas as pd

from app.config.settings import get_settings
from app.database.mongo import mongo_manager
from app.services.s3_storage import s3_storage
from app.utils.logger import get_logger
from etl.extraction import extract_csv_bytes
from etl.validation import validate_dataframe
from etl.cleaning import clean_dataframe
from etl.transformation import transform_dataframe

logger = get_logger(__name__)

COLLECTION_DATASET_META = "dataset_metadata"
COLLECTION_ETL_HISTORY = "etl_execution_history"
COLLECTION_PROCESSED_RECORDS = "processed_agricultural_records"


def run_etl_pipeline(file_bytes: bytes, filename: str) -> Dict[str, Any]:
    """
    Execute the complete ETL pipeline:
    Extraction -> Validation -> Cleaning -> Transformation -> Quality Report -> Persistence.
    """
    settings = get_settings()
    dataset_id = f"ds_{uuid.uuid4().hex[:12]}"
    started_at = datetime.now(timezone.utc)

    # 1. Extraction
    raw_df, extraction_info = extract_csv_bytes(file_bytes, filename, dataset_id)

    # 2. Schema & Data Quality Validation
    validation_report = validate_dataframe(raw_df)

    if not validation_report["schemaValid"]:
        history_doc = {
            "datasetId": dataset_id,
            "fileName": filename,
            "uploadedAt": started_at.isoformat(),
            "status": "FAILED_SCHEMA",
            "totalRows": validation_report["totalRows"],
            "validRows": 0,
            "failedRowsCount": validation_report["invalidRowCount"],
            "duplicateRowsCount": 0,
            "qualityScore": 0.0,
            "validationReport": validation_report,
            "cleaningSummary": None,
            "transformationSummary": None,
        }
        mongo_manager.insert_one(COLLECTION_ETL_HISTORY, history_doc)
        return {
            "datasetId": dataset_id,
            "fileName": filename,
            "status": "FAILED_SCHEMA",
            "uploadedAt": started_at.isoformat(),
            "qualityScore": 0.0,
            "validationReport": validation_report,
            "cleaningSummary": None,
            "transformationSummary": None,
            "previewRecords": [],
        }

    # 3. Cleaning
    cleaned_df, cleaning_summary = clean_dataframe(
        raw_df, validation_report["failedRows"]
    )

    # 4. Transformation & Normalization
    transformed_df, transformation_summary = transform_dataframe(cleaned_df)

    # 5. Save processed CSV & optional S3 upload
    processed_dir = settings.datasets_dir / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)
    processed_path = processed_dir / f"{dataset_id}_processed.csv"
    transformed_df.to_csv(processed_path, index=False)
    s3_processed = s3_storage.upload_file(
        processed_path, f"datasets/processed/{processed_path.name}"
    )

    # 6. Compute overall Data Quality Score (0-100)
    total_rows = max(validation_report["totalRows"], 1)
    valid_rows = len(transformed_df)
    quality_score = round((valid_rows / total_rows) * 100.0, 2) if validation_report["totalRows"] > 0 else 0.0

    status = "COMPLETED" if valid_rows > 0 else "COMPLETED_WITH_NO_VALID_ROWS"

    # 7. Persist DatasetMetadata, ETLExecutionHistory, and Processed Records
    json_safe_df = transformed_df.replace([np.inf, -np.inf], np.nan)
    json_safe_df = json_safe_df.astype(object).where(pd.notnull(json_safe_df))
    records_to_store: List[Dict[Any, Any]] = json_safe_df.to_dict(orient="records")
    for rec in records_to_store:
        rec["datasetId"] = dataset_id
        rec["ingestedAt"] = started_at.isoformat()

    if records_to_store:
        mongo_manager.insert_many(COLLECTION_PROCESSED_RECORDS, records_to_store)

    dataset_meta = {
        "datasetId": dataset_id,
        "fileName": filename,
        "uploadedAt": started_at.isoformat(),
        "rawPath": extraction_info["rawPath"],
        "processedPath": str(processed_path),
        "fileSizeBytes": extraction_info["fileSizeBytes"],
        "s3Raw": extraction_info["s3"],
        "s3Processed": s3_processed,
        "columns": list(transformed_df.columns),
        "rowCount": valid_rows,
        "status": status,
    }
    mongo_manager.insert_one(COLLECTION_DATASET_META, dataset_meta)

    history_doc = {
        "datasetId": dataset_id,
        "fileName": filename,
        "uploadedAt": started_at.isoformat(),
        "completedAt": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "totalRows": validation_report["totalRows"],
        "validRows": valid_rows,
        "failedRowsCount": validation_report["invalidRowCount"],
        "duplicateRowsCount": cleaning_summary["duplicatesRemoved"],
        "qualityScore": quality_score,
        "validationReport": validation_report,
        "cleaningSummary": cleaning_summary,
        "transformationSummary": transformation_summary,
    }
    mongo_manager.insert_one(COLLECTION_ETL_HISTORY, history_doc)

    logger.info(
        "ETL pipeline finished",
        extra={"extra_data": {"dataset_id": dataset_id, "status": status, "valid_rows": valid_rows}},
    )

    return {
        "datasetId": dataset_id,
        "fileName": filename,
        "status": status,
        "uploadedAt": started_at.isoformat(),
        "qualityScore": quality_score,
        "validationReport": validation_report,
        "cleaningSummary": cleaning_summary,
        "transformationSummary": transformation_summary,
        "previewRecords": json_safe_df.head(25).to_dict(orient="records"),
    }


def get_etl_history(limit: int = 25) -> List[Dict[str, Any]]:
    return mongo_manager.find_recent(COLLECTION_ETL_HISTORY, limit=limit)


def get_dataset_records(dataset_id: str, limit: int = 100) -> Dict[str, Any]:
    meta = mongo_manager.find_one(COLLECTION_DATASET_META, {"datasetId": dataset_id})
    history = mongo_manager.find_one(COLLECTION_ETL_HISTORY, {"datasetId": dataset_id})
    records = mongo_manager.find_recent(
        COLLECTION_PROCESSED_RECORDS, {"datasetId": dataset_id}, limit=limit
    )
    return {
        "datasetId": dataset_id,
        "metadata": meta,
        "history": history,
        "records": records,
    }
