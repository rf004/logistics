from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from app.config.settings import get_settings
from app.database.mongo import mongo_manager

COLLECTION_MODEL_META = "ml_model_metadata"


def run_delivery_or_clustering_experiment(dataset_path: Optional[Path] = None) -> Dict[str, Any]:
    """
    Inspect dataset for historical delivery delay labels (`delivery_delayed`).
    Because historical delivery outcome timestamps/labels are unavailable in the
    current dataset, executes a K-Means clustering experiment to segment
    agricultural produce shipments by perishability & volume profile.
    """
    settings = get_settings()
    source_path = dataset_path or (settings.datasets_dir / "spoilage_labeled_benchmark.csv")
    if not source_path.exists():
        raise FileNotFoundError(f"Dataset not found: {source_path}")

    df = pd.read_csv(source_path)
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]

    has_delay_labels = "delivery_delayed" in df.columns

    feature_cols = [
        c
        for c in ["quantity", "shelf_life_days", "temperature", "humidity", "transport_duration_hours"]
        if c in df.columns
    ]
    if len(feature_cols) < 2:
        raise ValueError("Insufficient numeric features for clustering experiment.")

    X = df[feature_cols].fillna(df[feature_cols].median())
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    n_clusters = min(3, max(2, len(df) // 5))
    kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
    labels = kmeans.fit_predict(X_scaled)
    sil_score = float(silhouette_score(X_scaled, labels)) if len(set(labels)) > 1 else 0.0

    df["cluster"] = labels
    cluster_summaries = []
    for cid in sorted(df["cluster"].unique()):
        sub = df[df["cluster"] == cid]
        cluster_summaries.append(
            {
                "clusterId": int(cid),
                "sampleCount": int(len(sub)),
                "topCrops": sub["crop_type"].value_counts().head(3).index.tolist()
                if "crop_type" in sub.columns
                else [],
                "avgQuantity": round(float(sub["quantity"].mean()), 2) if "quantity" in sub.columns else None,
                "avgShelfLifeDays": round(float(sub["shelf_life_days"].mean()), 2)
                if "shelf_life_days" in sub.columns
                else None,
                "avgTransportHours": round(float(sub["transport_duration_hours"].mean()), 2)
                if "transport_duration_hours" in sub.columns
                else None,
            }
        )

    result = {
        "experimentType": "kmeans_logistics_segmentation",
        "deliveryDelayLabelsAvailable": has_delay_labels,
        "limitationNote": (
            "Historical delivery delay outcome labels ('delivery_delayed') are not present in the "
            "current dataset or TransportPlan schema. Instead of manufacturing synthetic delay labels, "
            "K-Means clustering was executed on real produce & transport attributes."
        ),
        "nClusters": int(n_clusters),
        "silhouetteScore": round(sil_score, 4),
        "featuresUsed": feature_cols,
        "clusters": cluster_summaries,
        "evaluatedAt": datetime.now(timezone.utc).isoformat(),
    }

    mongo_manager.insert_one(
        COLLECTION_MODEL_META,
        {"modelName": "logistics_clustering_experiment", **result},
    )
    return result
