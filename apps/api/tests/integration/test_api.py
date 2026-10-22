"""Typed HTTP behavior, CORS, startup degradation, and genuine local RAG chat."""

import pytest
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver

from ai_support_agent.agent.graph import SupportAgent, checkpoint_serializer
from ai_support_agent.agent.providers import DeepSeekProvider, OpenAIProvider
from ai_support_agent.main import create_app


def test_mock_contract(settings, agent):
    with TestClient(create_app(settings, agent)) as client:
        assert client.get("/health").json()["status"] == "ok"
        response = client.post("/chat", json={"message": "What is the refund policy?"})
        assert response.status_code == 200
        data = response.json()
        assert data["thread_id"] and data["provider"] == "mock"
        assert data["sources"][0]["document_id"] == "refunds"
        assert data["tools_used"] == ["search_knowledge_base"]
        assert "chain_of_thought" not in data
        assert client.get("/openapi.json").json()["components"]["schemas"]["ChatResponse"]


@pytest.mark.parametrize(
    "body",
    [
        {"message": ""},
        {"message": "   "},
        {"message": "x" * 2001},
        {"message": "hi", "thread_id": "../bad"},
        {"message": "hi", "extra": True},
    ],
)
def test_validation(settings, agent, body):
    with TestClient(create_app(settings, agent)) as client:
        assert client.post("/chat", json=body).status_code == 422


def test_cors(settings, agent):
    with TestClient(create_app(settings, agent)) as client:
        allowed = client.options(
            "/chat",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert allowed.headers["access-control-allow-origin"] == "http://localhost:3000"
        denied = client.options(
            "/chat",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "POST",
            },
        )
        assert "access-control-allow-origin" not in denied.headers


def test_missing_index_still_starts(settings):
    with TestClient(create_app(settings)) as client:
        assert client.get("/health").json()["status"] == "degraded"
        assert client.post("/chat", json={"message": "Hi"}).status_code == 503


@pytest.mark.parametrize(
    "provider,key_name,provider_class",
    [
        ("openai", "OPENAI_API_KEY", OpenAIProvider),
        ("deepseek", "DEEPSEEK_API_KEY", DeepSeekProvider),
    ],
)
def test_live_missing_key_is_safe(settings, agent, provider, key_name, provider_class):
    settings.ai_provider = provider
    agent.provider = provider_class(settings)
    agent.settings.ai_provider = provider
    with TestClient(create_app(settings, agent)) as client:
        health = client.get("/health").json()
        assert health["provider"] == provider and not health["inference_ready"]
        response = client.post("/chat", json={"message": "hi"})
        assert response.status_code == 503
        assert key_name in response.json()["detail"]
        assert "Traceback" not in response.text


@pytest.mark.real_rag
def test_real_api_rag_pricing(real_kb, pricing):
    settings, kb, _ = real_kb
    agent = SupportAgent(
        settings, kb, pricing, checkpointer=InMemorySaver(serde=checkpoint_serializer())
    )
    with TestClient(create_app(settings, agent)) as client:
        response = client.post(
            "/chat",
            json={
                "message": "If I upgrade to Pro for three months, how much will it cost?",
            },
        ).json()
        assert "87.00" in response["answer"]
        assert response["sources"]
        assert set(response["tools_used"]) == {
            "search_knowledge_base",
            "calculate_subscription_price",
        }
