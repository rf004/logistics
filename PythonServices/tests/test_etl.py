from fastapi.testclient import TestClient
from app.config.settings import get_settings
from app.main import app

client = TestClient(app)
HEADERS = {"X-Internal-API-Key": get_settings().internal_service_api_key}


def test_etl_valid_csv():
    csv_content = (
        "farm_id,crop_type,quantity,harvest_date,shelf_life_days,temperature,humidity,storage_condition\n"
        "F1,tomato,1000,2026-12-25,7,24.5,70,ambient\n"
        "F2,spinach,500,2026-12-27,3,6.0,85,refrigerated\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/etl/upload",
        headers=HEADERS,
        files={"file": ("valid.csv", csv_content, "text/csv")},
    )
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["status"] == "COMPLETED"
    assert body["validationReport"]["schemaValid"] is True
    assert body["cleaningSummary"]["cleanedRows"] == 2
    assert body["previewRecords"][0]["crop_type"] == "Tomato"
    assert body["previewRecords"][0]["storage_condition"] == "AMBIENT"


def test_etl_invalid_file_extension():
    resp = client.post(
        "/api/etl/upload",
        headers=HEADERS,
        files={"file": ("bad.txt", b"hello", "text/plain")},
    )
    assert resp.status_code == 400


def test_etl_empty_dataset():
    resp = client.post(
        "/api/etl/upload",
        headers=HEADERS,
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert resp.status_code == 400


def test_etl_missing_required_columns():
    csv_content = b"farm_id,crop_type\nF1,Tomato\n"
    resp = client.post(
        "/api/etl/upload",
        headers=HEADERS,
        files={"file": ("missing_cols.csv", csv_content, "text/csv")},
    )
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["status"] == "FAILED_SCHEMA"
    assert "quantity" in body["validationReport"]["missingColumns"]


def test_etl_missing_values_duplicates_and_invalid_numeric():
    csv_content = (
        "farm_id,crop_type,quantity,harvest_date,shelf_life_days,temperature,humidity\n"
        "F1,Tomato,1000,2026-12-25,7,25,70\n"
        "F1,Tomato,1000,2026-12-25,7,25,70\n"
        "F2,Spinach,-50,2026-12-26,3,10,80\n"
        "F3,Potato,800,2026-12-20,30,,\n"
        ",Carrot,300,2026-12-20,10,15,60\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/etl/upload",
        headers=HEADERS,
        files={"file": ("dirty.csv", csv_content, "text/csv")},
    )
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert body["validationReport"]["duplicateRowCount"] == 1
    assert body["validationReport"]["invalidRowCount"] == 2
    assert body["cleaningSummary"]["duplicatesRemoved"] == 1
    assert body["cleaningSummary"]["cleanedRows"] == 2


def test_etl_template_download():
    resp = client.get("/api/etl/template")
    assert resp.status_code == 200
    assert "farm_id,crop_type" in resp.text
