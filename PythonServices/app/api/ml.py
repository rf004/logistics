from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import verify_internal_api_key
from app.database.mongo import mongo_manager
from etl.pipeline import COLLECTION_DATASET_META
from ml.spoilage_prediction.model import (
    COLLECTION_MODEL_META,
    COLLECTION_PRED_HISTORY,
    predict_spoilage_risk,
    train_spoilage_model,
)
from ml.demand_forecasting.model import (
    COLLECTION_FORECAST_HISTORY,
    predict_demand,
    train_demand_forecast_model,
)
from ml.delivery_risk.clustering import run_delivery_or_clustering_experiment

router = APIRouter(prefix="/api/ml", tags=["Machine Learning"])


class TrainRequest(BaseModel):
    datasetId: Optional[str] = None


class SpoilagePredictRequest(BaseModel):
    crop_type: str = Field(..., min_length=1)
    quantity: float = Field(..., gt=0)
    shelf_life_days: float = Field(..., gt=0)
    harvest_age_days: float = Field(default=1.0, ge=0)
    temperature: float = Field(default=24.0, ge=-25, le=65)
    humidity: float = Field(default=70.0, ge=0, le=100)
    storage_condition: str = Field(default="AMBIENT")
    transport_duration_hours: float = Field(default=4.0, ge=0)


class FarmSpoilageItem(BaseModel):
    farmId: str
    productName: str
    productType: Optional[str] = None
    quantity: float
    shelfLifeHours: float
    elapsedHours: float = 0.0
    temperature: float = 24.0
    humidity: float = 70.0
    storage_condition: str = "AMBIENT"
    transport_duration_hours: float = 4.0


class BatchFarmSpoilageRequest(BaseModel):
    farms: List[FarmSpoilageItem]


class DemandPredictRequest(BaseModel):
    crop_type: str = Field(..., min_length=1)
    location: str = Field(default="Nashik")
    month: int = Field(default=12, ge=1, le=12)
    season: Optional[str] = None
    quantity: float = Field(default=1200.0, gt=0)
    temperature: float = Field(default=24.0, ge=-25, le=65)
    humidity: float = Field(default=70.0, ge=0, le=100)
    forecast_period: str = Field(default="Next 30 Days")


def _resolve_dataset_path(dataset_id: Optional[str]) -> Optional[Path]:
    if not dataset_id:
        return None
    meta = mongo_manager.find_one(COLLECTION_DATASET_META, {"datasetId": dataset_id})
    if not meta or not meta.get("processedPath"):
        raise HTTPException(status_code=404, detail=f"Dataset '{dataset_id}' not found")
    return Path(meta["processedPath"])


@router.post("/spoilage/train", dependencies=[Depends(verify_internal_api_key)])
async def train_spoilage(req: TrainRequest = TrainRequest()):
    ds_path = _resolve_dataset_path(req.datasetId)
    result = train_spoilage_model(ds_path)
    return {"success": True, "data": result}


@router.post("/spoilage/predict", dependencies=[Depends(verify_internal_api_key)])
async def predict_spoilage(req: SpoilagePredictRequest):
    result = predict_spoilage_risk(req.model_dump())
    return {"success": True, "data": result}


@router.post("/spoilage/predict-farms", dependencies=[Depends(verify_internal_api_key)])
async def predict_farms_spoilage(req: BatchFarmSpoilageRequest):
    predictions = []
    for f in req.farms:
        pred = predict_spoilage_risk(
            {
                "crop_type": f.productName,
                "quantity": f.quantity,
                "shelf_life_days": max(f.shelfLifeHours / 24.0, 0.25),
                "harvest_age_days": max(f.elapsedHours / 24.0, 0.0),
                "temperature": f.temperature,
                "humidity": f.humidity,
                "storage_condition": f.storage_condition,
                "transport_duration_hours": f.transport_duration_hours,
            },
            log_history=False,
        )
        predictions.append(
            {
                "farmId": f.farmId,
                "productName": f.productName,
                "risk_level": pred["risk_level"],
                "risk_score": pred["risk_score"],
                "recommendation": pred["recommendation"],
            }
        )
    return {"success": True, "data": predictions}


@router.post("/demand-forecast/train", dependencies=[Depends(verify_internal_api_key)])
async def train_demand(req: TrainRequest = TrainRequest()):
    ds_path = _resolve_dataset_path(req.datasetId)
    result = train_demand_forecast_model(ds_path)
    return {"success": True, "data": result}


@router.post("/demand-forecast/predict", dependencies=[Depends(verify_internal_api_key)])
async def forecast_demand(req: DemandPredictRequest):
    result = predict_demand(req.model_dump())
    return {"success": True, "data": result}


@router.post("/delivery-risk/cluster", dependencies=[Depends(verify_internal_api_key)])
async def run_clustering(req: TrainRequest = TrainRequest()):
    ds_path = _resolve_dataset_path(req.datasetId)
    result = run_delivery_or_clustering_experiment(ds_path)
    return {"success": True, "data": result}


@router.get("/models", dependencies=[Depends(verify_internal_api_key)])
async def get_models_summary():
    # Ensure baseline models exist on first query if not yet trained
    spoilage_meta = mongo_manager.find_one(
        COLLECTION_MODEL_META, {"modelName": "spoilage_risk_classifier"}
    )
    if not spoilage_meta:
        spoilage_meta = train_spoilage_model()

    demand_meta = mongo_manager.find_one(
        COLLECTION_MODEL_META, {"modelName": "demand_forecaster"}
    )
    if not demand_meta:
        demand_meta = train_demand_forecast_model()

    cluster_meta = mongo_manager.find_one(
        COLLECTION_MODEL_META, {"modelName": "logistics_clustering_experiment"}
    )
    if not cluster_meta:
        cluster_meta = run_delivery_or_clustering_experiment()

    return {
        "success": True,
        "data": {
            "spoilageClassifier": spoilage_meta,
            "demandForecaster": demand_meta,
            "clusteringExperiment": cluster_meta,
        },
    }


@router.get("/history", dependencies=[Depends(verify_internal_api_key)])
async def get_ml_history(limit: int = 25):
    spoilage_history = mongo_manager.find_recent(COLLECTION_PRED_HISTORY, limit=limit)
    forecast_history = mongo_manager.find_recent(COLLECTION_FORECAST_HISTORY, limit=limit)
    return {
        "success": True,
        "data": {
            "spoilagePredictions": spoilage_history,
            "demandForecasts": forecast_history,
        },
    }
