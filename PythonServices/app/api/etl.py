from pathlib import Path
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from app.api.deps import verify_internal_api_key
from app.config.settings import get_settings
from app.database.mongo import mongo_manager
from etl.extraction import ExtractionError
from etl.pipeline import (
    COLLECTION_DATASET_META,
    get_dataset_records,
    get_etl_history,
    run_etl_pipeline,
)
from etl.spark_processor import run_distributed_aggregation

router = APIRouter(prefix="/api/etl", tags=["ETL Pipeline"])


@router.post("/upload", dependencies=[Depends(verify_internal_api_key)])
async def upload_dataset(file: UploadFile = File(...)):
    try:
        file_bytes = await file.read()
        result = run_etl_pipeline(file_bytes, file.filename or "upload.csv")
        return {"success": True, "data": result}
    except ExtractionError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/history", dependencies=[Depends(verify_internal_api_key)])
async def etl_history(limit: int = 25):
    history = get_etl_history(limit=min(max(limit, 1), 100))
    return {"success": True, "data": history}


@router.get("/datasets/{dataset_id}/records", dependencies=[Depends(verify_internal_api_key)])
async def dataset_records(dataset_id: str, limit: int = 100):
    result = get_dataset_records(dataset_id, limit=min(max(limit, 1), 500))
    if not result["metadata"] and not result["history"]:
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    return {"success": True, "data": result}


@router.post("/datasets/{dataset_id}/spark-summary", dependencies=[Depends(verify_internal_api_key)])
async def spark_summary(dataset_id: str):
    meta = mongo_manager.find_one(COLLECTION_DATASET_META, {"datasetId": dataset_id})
    if not meta or not meta.get("processedPath"):
        raise HTTPException(status_code=404, detail=f"Processed dataset '{dataset_id}' not found")
    try:
        summary = run_distributed_aggregation(Path(meta["processedPath"]))
        return {"success": True, "data": summary}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/template")
async def download_template():
    settings = get_settings()
    template_path = settings.datasets_dir / "sample_agriculture_dataset.csv"
    if not template_path.exists():
        raise HTTPException(status_code=404, detail="Sample CSV template not found")
    return FileResponse(
        path=template_path,
        media_type="text/csv",
        filename="agriculture_logistics_template.csv",
    )
