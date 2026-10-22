"""Offline SDK transport tests for the live DeepSeek wire contract and validation."""

import json

import httpx
import httpx2
import pytest
from conftest import FixtureRetriever
from langchain_core.messages import HumanMessage
from langchain_deepseek import ChatDeepSeek
from langgraph.checkpoint.memory import InMemorySaver
from openai import OpenAI
from pydantic import SecretStr

from ai_support_agent.agent.graph import SupportAgent, add_usage, checkpoint_serializer
from ai_support_agent.agent.providers import DeepSeekProvider
from ai_support_agent.core.errors import ConfigurationError, ModelError
from ai_support_agent.tools.definitions import create_tools


@pytest.fixture(autouse=True)
def prohibit_external_http(monkeypatch):
    """Fail before transport if either SDK HTTP backend escapes the offline fixture."""
    original_send = httpx.Client.send

    def guarded_send(client, *args, **kwargs):
        if not isinstance(client._transport, httpx.MockTransport):
            raise AssertionError("External HTTP blocked in provider tests")
        return original_send(client, *args, **kwargs)

    def blocked_send(*args, **kwargs):
        raise AssertionError("External HTTP blocked in provider tests")

    monkeypatch.setattr(httpx.Client, "send", guarded_send)
    monkeypatch.setattr(httpx2.Client, "send", blocked_send)


def completion(message):
    return {
        "id": "offline-completion",
        "object": "chat.completion",
        "created": 0,
        "model": "deepseek-flash",
        "choices": [{"index": 0, "message": message, "finish_reason": "stop"}],
        "usage": {
            "prompt_tokens": 10,
            "completion_tokens": 5,
            "total_tokens": 15,
            "prompt_cache_hit_tokens": 4,
            "prompt_cache_miss_tokens": 6,
        },
    }


def test_deepseek_wire_contract_and_cached_usage(settings, source, pricing):
    settings.ai_provider = "deepseek"
    settings.deepseek_api_key = SecretStr("offline-test-fixture")
    provider = DeepSeekProvider(settings)
    model = provider.model()
    assert isinstance(model, ChatDeepSeek)
    requests = []

    def handler(request):
        body = json.loads(request.content)
        requests.append(body)
        assert str(request.url) == "https://api.deepseek.com/chat/completions"
        assert body["model"] == "deepseek-flash"
        assert body["max_tokens"] == settings.model_output_tokens
        assert body["thinking"] == {"type": "disabled"}
        assert "max_completion_tokens" not in body
        assert "parallel_tool_calls" not in body
        if "tools" in body:
            assert {t["function"]["name"] for t in body["tools"]} == {
                "search_knowledge_base",
                "calculate_subscription_price",
            }
            message = {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": "search",
                        "type": "function",
                        "function": {
                            "name": "search_knowledge_base",
                            "arguments": '{"query":"refund"}',
                        },
                    }
                ],
            }
        else:
            assert body["response_format"] == {"type": "json_object"}
            assert "Example JSON" in body["messages"][0]["content"]
            message = {
                "role": "assistant",
                "content": json.dumps(
                    {
                        "answer": "The fictional request window is 14 days.",
                        "source_ids": [source.chunk_id],
                        "abstained": False,
                    }
                ),
            }
        return httpx.Response(200, json=completion(message))

    with httpx.Client(transport=httpx.MockTransport(handler)) as http:
        client = OpenAI(
            api_key="offline-test-fixture", base_url="https://api.deepseek.com", http_client=http
        )
        model.client = client.chat.completions
        model.root_client = client
        decision = provider.decide(
            [HumanMessage("refund")],
            list(create_tools(FixtureRetriever([source]), pricing).values()),
        )
        assert decision.tool_calls[0]["name"] == "search_knowledge_base"
        draft, raw = provider.synthesize("refund", [], [source], [], [])
    assert draft.source_ids == [source.chunk_id]
    usage = add_usage(add_usage({}, decision), raw)
    assert usage == {"requests": 2, "input_tokens": 20, "output_tokens": 10, "cached_tokens": 8}
    assert len(requests) == 2


@pytest.mark.parametrize("content", ["", "not json", '{"answer":"invalid","source_ids":100}'])
def test_invalid_deepseek_json_fails_safely(settings, content):
    settings.deepseek_api_key = SecretStr("offline-test-fixture")
    provider = DeepSeekProvider(settings)
    model = provider.model()
    with httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200, json=completion({"role": "assistant", "content": content})
            )
        )
    ) as http:
        client = OpenAI(
            api_key="offline-test-fixture", base_url="https://api.deepseek.com", http_client=http
        )
        model.client = client.chat.completions
        model.root_client = client
        with pytest.raises(ModelError, match="answer contract"):
            provider.synthesize("refund", [], [], [], [])


def test_deepseek_does_not_fall_back_to_openai_key(settings):
    settings.ai_provider = "deepseek"
    settings.openai_api_key = SecretStr("offline-test-fixture")
    assert not settings.live_api_key().get_secret_value()
    with pytest.raises(ConfigurationError, match="DEEPSEEK_API_KEY"):
        DeepSeekProvider(settings).model()


def test_graph_selects_deepseek(settings, pricing, source):
    settings.ai_provider = "deepseek"
    agent = SupportAgent(
        settings,
        FixtureRetriever([source]),
        pricing,
        checkpointer=InMemorySaver(serde=checkpoint_serializer()),
    )
    assert isinstance(agent.provider, DeepSeekProvider)
