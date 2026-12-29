from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.config.settings import get_settings
from app.database.mongo import mongo_manager
from app.services.s3_storage import s3_storage
from app.utils.logger import get_logger

logger = get_logger(__name__)

MODEL_FILENAME = "demand_forecast_model.joblib"
COLLECTION_MODEL_META = "ml_model_metadata"
COLLECTION_FORECAST_HISTORY = "demand_forecast_history"

CATEGORICAL_FEATURES = ["crop_type", "location", "season"]
NUMERIC_FEATURES = ["month", "quantity", "temperature", "humidity"]
ALL_FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES


def _month_to_season(month: int) -> str:
    if month in (12, 1, 2):
        return "WINTER"
    if month in (3, 4, 5):
        return "SUMMER"
    if month in (6, 7, 8, 9):
        return "MONSOON"
    return "POST_MONSOON"


def train_demand_forecast_model(dataset_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Train agricultural demand forecasting regressors using strict chronological validation
    (sorted by harvest_date ascending; past 80% train, most recent 20% test).
    """
    settings = get_settings()
    source_path = dataset_path or (settings.datasets_dir / "spoilage_labeled_benchmark.csv")
    if not source_path.exists():
        raise FileNotFoundError(f"Forecasting dataset not found: {source_path}")

    df = pd.read_csv(source_path)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    if "historical_demand" not in df.columns or "harvest_date" not in df.columns:
        raise ValueError("Dataset must contain 'historical_demand' and 'harvest_date' columns.")

    df["harvest_date_parsed"] = pd.to_datetime(df["harvest_date"], errors="coerce")
    df = df.dropna(subset=["harvest_date_parsed", "historical_demand"]).sort_values(
        "harvest_date_parsed"
    ).reset_index(drop=True)

    df["month"] = df["harvest_date_parsed"].dt.month.astype(int)
    df["season"] = df["month"].apply(_month_to_season)
    if "location" not in df.columns:
        df["location"] = "Unknown"

    X = df[ALL_FEATURES].copy()
    y = df["historical_demand"].astype(float)

    split_idx = max(int(len(df) * 0.8), 1)
    X_train, X_test = X.iloc[:split_idx], X.iloc[split_idx:]
    y_train, y_test = y.iloc[:split_idx], y.iloc[split_idx:]
    test_dates = df["harvest_date"].iloc[split_idx:].tolist()
    test_crops = df["crop_type"].iloc[split_idx:].tolist()

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ]
    )

    candidates = {
        "RidgeRegression": Ridge(alpha=1.0),
        "RandomForestRegressor": RandomForestRegressor(n_estimators=120, random_state=42),
        "GradientBoostingRegressor": GradientBoostingRegressor(n_estimators=100, random_state=42),
    }

    evaluations: List[Dict[str, Any]] = []
    best_name = None
    best_pipeline = None
    best_rmse = float("inf")
    best_series: List[Dict[str, Any]] = []

    for name, reg in candidates.items():
        pipe = Pipeline(steps=[("preprocessor", preprocessor), ("regressor", reg)])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)

        mae = float(mean_absolute_error(y_test, preds))
        rmse = float(np.sqrt(mean_squared_error(y_test, preds)))
        r2 = float(r2_score(y_test, preds)) if len(y_test) > 1 else 0.0

        evaluations.append(
            {
                "algorithm": name,
                "mae": round(mae, 2),
                "rmse": round(rmse, 2),
                "r2": round(r2, 4),
            }
        )

        if rmse < best_rmse:
            best_rmse = rmse
            best_name = name
            best_pipeline = pipe
            best_series = [
                {
                    "date": str(d),
                    "crop": str(c),
                    "actualDemand": round(float(act), 2),
                    "predictedDemand": round(float(pred), 2),
                }
                for d, c, act, pred in zip(test_dates, test_crops, y_test.tolist(), preds.tolist())
            ]

    model_path = settings.artifacts_dir / MODEL_FILENAME
    joblib.dump(best_pipeline, model_path)
    s3_info = s3_storage.upload_file(model_path, f"artifacts/{MODEL_FILENAME}")

    best_metrics = next(e for e in evaluations if e["algorithm"] == best_name)
    metadata = {
        "modelName": "demand_forecaster",
        "validationStrategy": "chronological_80_20_split",
        "selectedAlgorithm": best_name,
        "datasetSource": source_path.name,
        "trainSamples": int(len(X_train)),
        "testSamples": int(len(X_test)),
        "metrics": best_metrics,
        "candidateEvaluations": evaluations,
        "actualVsPredicted": best_series,
        "artifactPath": str(model_path),
        "s3": s3_info,
        "trainedAt": datetime.now(timezone.utc).isoformat(),
    }
    mongo_manager.insert_one(COLLECTION_MODEL_META, metadata)
    logger.info("Trained demand forecasting model", extra={"extra_data": {"algorithm": best_name, "rmse": best_rmse}})
    return metadata


def _load_or_train_demand_model():
    settings = get_settings()
    model_path = settings.artifacts_dir / MODEL_FILENAME
    if not model_path.exists():
        train_demand_forecast_model()
    return joblib.load(model_path)


def predict_demand(payload: Dict[str, Any], log_history: bool = True) -> Dict[str, Any]:
    pipeline = _load_or_train_demand_model()
    month = int(payload.get("month", datetime.now(timezone.utc).month))
    season = str(payload.get("season") or _month_to_season(month)).upper()

    row = {
        "crop_type": str(payload.get("crop_type", "Tomato")).strip().title(),
        "location": str(payload.get("location", "Nashik")).strip().title(),
        "season": season,
        "month": month,
        "quantity": float(payload.get("quantity", 1200)),
        "temperature": float(payload.get("temperature", 24)),
        "humidity": float(payload.get("humidity", 70)),
    }

    pred_value = float(pipeline.predict(pd.DataFrame([row]))[0])
    pred_value = max(0.0, round(pred_value, 2))

    result = {
        "crop": row["crop_type"],
        "forecast_period": payload.get("forecast_period", "Next 30 Days"),
        "predicted_demand": pred_value,
        "unit": "kg",
        "input": row,
        "predictedAt": datetime.now(timezone.utc).isoformat(),
    }

    if log_history:
        mongo_manager.insert_one(COLLECTION_FORECAST_HISTORY, result)

    return result
