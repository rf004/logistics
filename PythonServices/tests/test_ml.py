from fastapi.testclient import TestClient
from app.config.settings import get_settings
from app.main import app

client = TestClient(app)
HEADERS = {"X-Internal-API-Key": get_settings().internal_service_api_key}


def test_spoilage_train_and_predict():
    train_resp = client.post("/api/ml/spoilage/train", headers=HEADERS, json={})
    assert train_resp.status_code == 200
    meta = train_resp.json()["data"]
    assert meta["selectedAlgorithm"] in {
        "LogisticRegression",
        "DecisionTree",
        "RandomForest",
        "GradientBoosting",
    }
    assert 0.0 <= meta["metrics"]["accuracy"] <= 1.0

    pred_resp = client.post(
        "/api/ml/spoilage/predict",
        headers=HEADERS,
        json={
            "crop_type": "Tomato",
            "quantity": 1000,
            "shelf_life_days": 7,
            "harvest_age_days": 5,
            "temperature": 32,
            "humidity": 85,
            "storage_condition": "AMBIENT",
            "transport_duration_hours": 8,
        },
    )
    assert pred_resp.status_code == 200
    pred = pred_resp.json()["data"]
    assert pred["risk_level"] in {"LOW", "MEDIUM", "HIGH"}
    assert 0.0 <= pred["risk_score"] <= 1.0


def test_spoilage_missing_labels_refuses_fabrication():
    # Upload unlabeled CSV via ETL, then try training spoilage model on it
    csv_content = (
        "farm_id,crop_type,quantity,harvest_date,shelf_life_days,temperature,humidity\n"
        "F1,Tomato,1000,2026-12-25,7,25,70\n"
        "F2,Spinach,500,2026-12-26,3,10,80\n"
    ).encode("utf-8")
    etl_resp = client.post(
        "/api/etl/upload",
        headers=HEADERS,
        files={"file": ("unlabeled.csv", csv_content, "text/csv")},
    )
    dataset_id = etl_resp.json()["data"]["datasetId"]

    train_resp = client.post(
        "/api/ml/spoilage/train", headers=HEADERS, json={"datasetId": dataset_id}
    )
    assert train_resp.status_code == 200
    assert train_resp.json()["data"]["status"] == "MISSING_TARGET_LABELS"


def test_demand_forecast_chronological_and_predict():
    train_resp = client.post("/api/ml/demand-forecast/train", headers=HEADERS, json={})
    assert train_resp.status_code == 200
    meta = train_resp.json()["data"]
    assert meta["validationStrategy"] == "chronological_80_20_split"
    assert "mae" in meta["metrics"]
    assert "rmse" in meta["metrics"]
    assert len(meta["actualVsPredicted"]) > 0

    pred_resp = client.post(
        "/api/ml/demand-forecast/predict",
        headers=HEADERS,
        json={"crop_type": "Tomato", "location": "Nashik", "month": 12, "quantity": 1200},
    )
    assert pred_resp.status_code == 200
    pred = pred_resp.json()["data"]
    assert pred["crop"] == "Tomato"
    assert pred["predicted_demand"] >= 0
    assert pred["unit"] == "kg"


def test_clustering_experiment():
    resp = client.post("/api/ml/delivery-risk/cluster", headers=HEADERS, json={})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["experimentType"] == "kmeans_logistics_segmentation"
    assert data["deliveryDelayLabelsAvailable"] is False
    assert len(data["clusters"]) >= 2


def test_invalid_prediction_input_returns_422():
    resp = client.post(
        "/api/ml/spoilage/predict",
        headers=HEADERS,
        json={"crop_type": "Tomato", "quantity": -10, "shelf_life_days": 7},
    )
    assert resp.status_code == 422
