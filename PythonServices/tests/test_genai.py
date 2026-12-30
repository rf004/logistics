import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import httpx
import pytest
from fastapi.testclient import TestClient
from app.config.settings import get_settings
from app.main import app
import genai.assistant as assistant
from genai.assistant import LLMProviderError

client = TestClient(app)
HEADERS = {"X-Internal-API-Key": get_settings().internal_service_api_key}


def test_gemini_404_does_not_retry_retired_models(monkeypatch):
    requested_urls = []

    class Response:
        status_code = 404

        @staticmethod
        def json():
            return {"error": {"message": "model not found"}}

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            requested_urls.append(url)
            return Response()

    monkeypatch.setattr(
        assistant,
        "get_settings",
        lambda: SimpleNamespace(
            gemini_api_key="test-key",
            gemini_model="gemini-3.8-flash",
            llm_timeout_seconds=1,
        ),
    )
    monkeypatch.setattr(assistant.httpx, "AsyncClient", lambda **kwargs: Client())

    with pytest.raises(LLMProviderError, match="HTTP 404"):
        asyncio.run(assistant.call_gemini_llm("test prompt"))

    assert requested_urls == [
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.8-flash:generateContent"
    ]


def test_gemini_503_retries_with_flash_lite(monkeypatch):
    requested_urls = []

    class Response:
        def __init__(self, status_code, body):
            self.status_code = status_code
            self.body = body

        def json(self):
            return self.body

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            requested_urls.append(url)
            if len(requested_urls) == 1:
                return Response(503, {"error": {"message": "busy"}})
            return Response(
                200,
                {"candidates": [{"content": {"parts": [{"text": "Fallback reply"}]}}]},
            )

    monkeypatch.setattr(
        assistant,
        "get_settings",
        lambda: SimpleNamespace(
            gemini_api_key="test-key",
            gemini_model="gemini-3.8-flash",
            llm_timeout_seconds=1,
        ),
    )
    monkeypatch.setattr(assistant.httpx, "AsyncClient", lambda **kwargs: Client())

    assert asyncio.run(assistant.call_gemini_llm("test prompt")) == "Fallback reply"
    assert requested_urls == [
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.8-flash:generateContent",
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.5-flash-lite:generateContent",
    ]


def test_gemini_timeout_retries_with_flash_lite(monkeypatch):
    requested_urls = []
    client_timeouts = []

    class Response:
        status_code = 200

        @staticmethod
        def json():
            return {"candidates": [{"content": {"parts": [{"text": "Fallback reply"}]}}]}

    class Client:
        def __init__(self, timeout):
            client_timeouts.append(timeout)

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            requested_urls.append(url)
            if len(requested_urls) == 1:
                raise httpx.ReadTimeout("primary model timed out")
            return Response()

    monkeypatch.setattr(
        assistant,
        "get_settings",
        lambda: SimpleNamespace(
            gemini_api_key="test-key",
            gemini_model="gemini-3.8-flash",
            llm_timeout_seconds=2,
        ),
    )
    monkeypatch.setattr(assistant.httpx, "AsyncClient", lambda **kwargs: Client(**kwargs))

    assert asyncio.run(assistant.call_gemini_llm("test prompt")) == "Fallback reply"
    assert requested_urls == [
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.8-flash:generateContent",
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.5-flash-lite:generateContent",
    ]
    assert client_timeouts == pytest.approx([2 / 3, 2 / 3])


def test_gemini_503_retries_through_latest_flash_lite(monkeypatch):
    requested_urls = []

    class Response:
        def __init__(self, status_code, body):
            self.status_code = status_code
            self.body = body

        def json(self):
            return self.body

    class Client:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, **kwargs):
            requested_urls.append(url)
            if len(requested_urls) < 3:
                return Response(503, {"error": {"message": "busy"}})
            return Response(
                200,
                {"candidates": [{"content": {"parts": [{"text": "Latest fallback reply"}]}}]},
            )

    monkeypatch.setattr(
        assistant,
        "get_settings",
        lambda: SimpleNamespace(
            gemini_api_key="test-key",
            gemini_model="gemini-3.8-flash",
            llm_timeout_seconds=3,
        ),
    )
    monkeypatch.setattr(assistant.httpx, "AsyncClient", lambda **kwargs: Client())

    assert asyncio.run(assistant.call_gemini_llm("test prompt")) == "Latest fallback reply"
    assert requested_urls == [
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.8-flash:generateContent",
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-3.5-flash-lite:generateContent",
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-flash-lite-latest:generateContent",
    ]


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


def test_ai_chat_shows_grounded_trucks_when_provider_is_unavailable():
    with patch(
        "genai.assistant.call_gemini_llm",
        new=AsyncMock(side_effect=LLMProviderError("LLM provider error (HTTP 503).")),
    ):
        resp = client.post(
            "/api/ai/chat",
            headers=HEADERS,
            json={
                "question": "Which trucks have available capacity?",
                "context": {
                    "trucks": [
                        {"name": "Demo Truck 01", "capacity": 20000, "available": True},
                        {"name": "Demo Truck 02", "capacity": 10000, "available": False},
                    ]
                },
            },
        )

    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["llmStatus"] == "unavailable"
    assert "Fleet availability" in data["answer"]
    assert "1 of 2 trucks available" in data["answer"]
    assert "Demo Truck 01" in data["answer"]
    assert "20,000 kg capacity" in data["answer"]
    assert "provider error" not in data["answer"].lower()
    assert data["llmError"] == "LLM provider error (HTTP 503)."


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
