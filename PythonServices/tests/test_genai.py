from unittest.mock import AsyncMock, patch
import httpx
from fastapi.testclient import TestClient
from app.config.settings import get_settings
from app.main import app
from genai.assistant import LLMProviderError

client = TestClient(app)
HEADERS = {"X-Internal-API-Key": get_settings().internal_service_api_key}


def test_ai_chat_valid_response_with_context():
    sample_ctx = {
        "farms": [{"_id": "f1", "name": "Green Valley", "productName": "Tomato", "quantity": 500}],
        "urgency": [{"farmId": "f1", "urgencyLevel": "CRITICAL", "urgencyScore": 92.5}],
    }
    with patch("genai.assistant.call_gemini_llm", new=AsyncMock(return_value="Green Valley (Tomato, 500kg) is CRITICAL with urgency score 92.5.")):
        resp = client.post(
            "/api/ai/chat",
            headers=HEADERS,
            json={"question": "Which farms are critical?", "context": sample_ctx},
        )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["llmStatus"] == "ok"
    assert "Green Valley" in data["answer"]
    assert "get_critical_farms" in data["toolsUsed"]


def test_ai_chat_missing_api_key_graceful():
    with patch("genai.assistant.call_gemini_llm", new=AsyncMock(side_effect=LLMProviderError("GEMINI_API_KEY is not configured"))):
        resp = client.post(
            "/api/ai/chat",
            headers=HEADERS,
            json={"question": "Which trucks are available?", "context": {"trucks": []}},
        )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["llmStatus"] == "unavailable"
    assert "GEMINI_API_KEY" in data["llmError"]


def test_ai_chat_provider_timeout_graceful():
    with patch("genai.assistant.call_gemini_llm", new=AsyncMock(side_effect=LLMProviderError("LLM provider request timed out."))):
        resp = client.post(
            "/api/ai/chat",
            headers=HEADERS,
            json={"question": "Summarize warehouses", "context": {"warehouses": []}},
        )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["llmStatus"] == "unavailable"
    assert "timed out" in data["llmError"]


def test_ai_tool_authorization_blocks_unlisted_tool():
    resp = client.post(
        "/api/ai/chat",
        headers=HEADERS,
        json={
            "question": "Run arbitrary db query",
            "requestedTools": ["execute_raw_mongodb_drop"],
        },
    )
    assert resp.status_code == 403


def test_ai_explain_and_reports_and_unsupported_report():
    with patch("genai.assistant.call_gemini_llm", new=AsyncMock(return_value="Farm A was prioritized due to higher urgencyScore.")):
        exp_resp = client.post(
            "/api/ai/explain",
            headers=HEADERS,
            json={"question": "Why was Farm A prioritized?", "context": {"farms": [], "urgency": [], "trucks": [], "warehouses": [], "transportPlans": []}},
        )
    assert exp_resp.status_code == 200
    assert exp_resp.json()["data"]["llmStatus"] == "ok"

    bad_report = client.post(
        "/api/ai/reports",
        headers=HEADERS,
        json={"reportType": "drop_all_tables"},
    )
    assert bad_report.status_code == 400
