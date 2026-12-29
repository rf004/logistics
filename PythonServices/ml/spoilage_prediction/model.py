from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, precision_score, recall_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

from app.config.settings import get_settings
from app.database.mongo import mongo_manager
from app.services.s3_storage import s3_storage
from app.utils.logger import get_logger

logger = get_logger(__name__)

MODEL_FILENAME = "spoilage_risk_model.joblib"
COLLECTION_MODEL_META = "ml_model_metadata"
COLLECTION_PRED_HISTORY = "ml_prediction_history"

CATEGORICAL_FEATURES = ["crop_type", "storage_condition"]
NUMERIC_FEATURES = [
    "quantity",
    "shelf_life_days",
    "harvest_age_days",
    "temperature",
    "humidity",
    "transport_duration_hours",
]
REQUIRED_FEATURES = CATEGORICAL_FEATURES + NUMERIC_FEATURES
VALID_LABELS = {"LOW", "MEDIUM", "HIGH"}


def train_spoilage_model(dataset_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Train and evaluate candidate classifiers for Produce Spoilage Risk Prediction.
    Explicitly checks for the target column `spoilage_risk` and refuses to invent
    ground-truth labels if missing.
    """
    settings = get_settings()
    source_path = dataset_path or (settings.datasets_dir / "spoilage_labeled_benchmark.csv")
    if not source_path.exists():
        raise FileNotFoundError(f"Training dataset not found: {source_path}")

    df = pd.read_csv(source_path)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    if "spoilage_risk" not in df.columns:
        return {
            "status": "MISSING_TARGET_LABELS",
            "modelName": "spoilage_risk_classifier",
            "message": (
                "Dataset does not contain 'spoilage_risk' target labels (LOW, MEDIUM, HIGH). "
                "Supervised classification cannot be trained without ground-truth labels."
            ),
            "requiredLabelColumn": "spoilage_risk",
            "allowedLabels": sorted(VALID_LABELS),
            "recommendation": (
                "Collect post-transport spoilage inspection labels or train using the "
                "documented benchmark dataset (spoilage_labeled_benchmark.csv)."
            ),
        }

    # Ensure harvest_age_days exists
    if "harvest_age_days" not in df.columns and "harvest_date" in df.columns:
        parsed = pd.to_datetime(df["harvest_date"], errors="coerce", utc=True)
        df["harvest_age_days"] = (
            (pd.Timestamp.now(tz="UTC") - parsed).dt.total_seconds() / 86400.0
        ).clip(lower=0.0).fillna(1.0)

    df["spoilage_risk"] = df["spoilage_risk"].astype(str).str.strip().str.upper()
    df = df[df["spoilage_risk"].isin(VALID_LABELS)].copy()

    missing_feats = [f for f in REQUIRED_FEATURES if f not in df.columns]
    if missing_feats:
        raise ValueError(f"Dataset missing required feature columns: {missing_feats}")

    X = df[REQUIRED_FEATURES].copy()
    y = df["spoilage_risk"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), NUMERIC_FEATURES),
            ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL_FEATURES),
        ]
    )

    candidates = {
        "LogisticRegression": LogisticRegression(max_iter=1000, random_state=42),
        "DecisionTree": DecisionTreeClassifier(max_depth=5, random_state=42),
        "RandomForest": RandomForestClassifier(n_estimators=100, random_state=42),
        "GradientBoosting": GradientBoostingClassifier(n_estimators=100, random_state=42),
    }

    evaluations: List[Dict[str, Any]] = []
    best_name = None
    best_pipeline = None
    best_f1 = -1.0

    for name, clf in candidates.items():
        pipe = Pipeline(steps=[("preprocessor", preprocessor), ("classifier", clf)])
        pipe.fit(X_train, y_train)
        preds = pipe.predict(X_test)

        acc = float(accuracy_score(y_test, preds))
        prec = float(precision_score(y_test, preds, average="weighted", zero_division=0))
        rec = float(recall_score(y_test, preds, average="weighted", zero_division=0))
        f1 = float(f1_score(y_test, preds, average="weighted", zero_division=0))

        evaluations.append(
            {
                "algorithm": name,
                "accuracy": round(acc, 4),
                "precisionWeighted": round(prec, 4),
                "recallWeighted": round(rec, 4),
                "f1Weighted": round(f1, 4),
            }
        )

        if f1 > best_f1:
            best_f1 = f1
            best_name = name
            best_pipeline = pipe

    model_path = settings.artifacts_dir / MODEL_FILENAME
    joblib.dump(best_pipeline, model_path)
    s3_info = s3_storage.upload_file(model_path, f"artifacts/{MODEL_FILENAME}")

    best_metrics = next(e for e in evaluations if e["algorithm"] == best_name)
    metadata = {
        "modelName": "spoilage_risk_classifier",
        "selectedAlgorithm": best_name,
        "datasetSource": source_path.name,
        "trainSamples": int(len(X_train)),
        "testSamples": int(len(X_test)),
        "features": REQUIRED_FEATURES,
        "classes": sorted(y.unique().tolist()),
        "metrics": best_metrics,
        "candidateEvaluations": evaluations,
        "artifactPath": str(model_path),
        "s3": s3_info,
        "trainedAt": datetime.now(timezone.utc).isoformat(),
    }
    mongo_manager.insert_one(COLLECTION_MODEL_META, metadata)
    logger.info("Trained spoilage risk model", extra={"extra_data": {"algorithm": best_name, "f1": best_f1}})
    return metadata


def _load_or_train_spoilage_model():
    settings = get_settings()
    model_path = settings.artifacts_dir / MODEL_FILENAME
    if not model_path.exists():
        train_spoilage_model()
    return joblib.load(model_path)


def predict_spoilage_risk(payload: Dict[str, Any], log_history: bool = True) -> Dict[str, Any]:
    """Predict spoilage risk (LOW, MEDIUM, HIGH) and probability score."""
    pipeline = _load_or_train_spoilage_model()

    row = {
        "crop_type": str(payload.get("crop_type", "Tomato")).strip().title(),
        "storage_condition": str(payload.get("storage_condition", "AMBIENT")).strip().upper(),
        "quantity": float(payload.get("quantity", 500)),
        "shelf_life_days": float(payload.get("shelf_life_days", 7)),
        "harvest_age_days": float(payload.get("harvest_age_days", 1)),
        "temperature": float(payload.get("temperature", 24)),
        "humidity": float(payload.get("humidity", 70)),
        "transport_duration_hours": float(payload.get("transport_duration_hours", 4)),
    }

    input_df = pd.DataFrame([row])
    predicted_label = str(pipeline.predict(input_df)[0])

    classes = list(pipeline.classes_)
    probs = pipeline.predict_proba(input_df)[0]
    prob_map = {str(c): round(float(p), 4) for c, p in zip(classes, probs)}

    # Risk score = probability of HIGH + 0.5 * probability of MEDIUM (0..1)
    risk_score = round(
        float(prob_map.get("HIGH", 0.0) + 0.5 * prob_map.get("MEDIUM", 0.0)), 4
    )

    if predicted_label == "HIGH":
        recommendation = "Prioritize immediate transportation and assign refrigerated truck if available"
    elif predicted_label == "MEDIUM":
        recommendation = "Schedule pickup in current planning cycle and monitor storage temperature"
    else:
        recommendation = "Standard logistics priority; maintain current storage conditions"

    result = {
        "risk_level": predicted_label,
        "risk_score": risk_score,
        "class_probabilities": prob_map,
        "recommendation": recommendation,
        "input": row,
        "predictedAt": datetime.now(timezone.utc).isoformat(),
    }

    if log_history:
        mongo_manager.insert_one(
            COLLECTION_PRED_HISTORY,
            {"modelName": "spoilage_risk_classifier", **result},
        )

    return result
