import httpx
import pytest
from pydantic import BaseModel

from neotrix import ai_provider


class Answer(BaseModel):
    answer: str


def response(status, body):
    return httpx.Response(status, json=body, request=httpx.Request("POST", "https://openrouter.ai/api/v1/chat/completions"))


def test_only_zero_price_free_models_are_candidates(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "openrouter/free")
    monkeypatch.setattr(ai_provider, "_catalog", None)
    monkeypatch.setattr(httpx, "get", lambda *args, **kwargs: response(200, {"data": [
        {"id": "free/model:free", "pricing": {"prompt": "0", "completion": "0"}},
        {"id": "paid/model", "pricing": {"prompt": "1", "completion": "1"}},
        {"id": "mispriced/model:free", "pricing": {"prompt": "1", "completion": "0"}}]}))
    assert [item["id"] for item in ai_provider.free_models()] == ["free/model:free"]
    assert ai_provider._candidates(False) == ["openrouter/free", "free/model:free"]


def test_empty_router_response_uses_verified_free_catalog_model(monkeypatch):
    monkeypatch.setenv("NEOTRIX_AI_ENABLED", "true")
    monkeypatch.setenv("AI_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "openrouter/free")
    monkeypatch.setenv("NEOTRIX_AI_RETRIES", "0")
    monkeypatch.setattr(ai_provider, "_provider_override", None)
    monkeypatch.setattr(ai_provider, "_catalog", (float("inf"), [{"id": "free/model:free", "context_length": 1000,
        "supported_parameters": []}]))
    called = []

    def post(*args, **kwargs):
        model = kwargs["json"]["model"]
        called.append(model)
        content = "" if model == "openrouter/free" else '{"answer":"Supported by evidence."}'
        return response(200, {"model": "free/model:free", "choices": [{"message": {"content": content}}],
                              "usage": {"prompt_tokens": 4, "completion_tokens": 5, "cost": 0}})

    monkeypatch.setattr(httpx, "post", post)
    result = ai_provider.infer("Evidence is supplied", engine="test", schema=Answer, use_cache=False)
    assert result.answer == "Supported by evidence."
    assert called == ["openrouter/free", "free/model:free"]
    assert ai_provider.status()["active_model"] == "free/model:free"


def test_paid_model_configuration_is_rejected(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "paid/model")
    monkeypatch.setattr(ai_provider, "_catalog", (float("inf"), []))
    with pytest.raises(ai_provider.AIProviderError, match="not a verified free"):
        ai_provider._candidates(False)


def test_rate_limit_never_selects_paid_model(monkeypatch):
    monkeypatch.setenv("NEOTRIX_AI_ENABLED", "true")
    monkeypatch.setenv("AI_PROVIDER", "openrouter")
    monkeypatch.setenv("AI_ALLOW_GROQ_FALLBACK", "false")
    monkeypatch.setenv("OPENROUTER_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "openrouter/free")
    monkeypatch.setenv("NEOTRIX_AI_RETRIES", "0")
    monkeypatch.setattr(ai_provider, "_provider_override", None)
    monkeypatch.setattr(ai_provider, "_catalog", (float("inf"), [{"id": "free/model:free", "context_length": 1000,
        "supported_parameters": []}]))
    attempted = []

    def limited(*args, **kwargs):
        attempted.append(kwargs["json"]["model"])
        return response(429, {"error": {"message": "rate limited"}})

    monkeypatch.setattr(httpx, "post", limited)
    with pytest.raises(ai_provider.AIProviderError, match="rate limit"):
        ai_provider.infer("Evidence", engine="test", use_cache=False)
    assert attempted == ["openrouter/free", "free/model:free"]


def test_timeout_is_reported_without_exposing_provider_details(monkeypatch):
    monkeypatch.setenv("NEOTRIX_AI_ENABLED", "true")
    monkeypatch.setenv("AI_PROVIDER", "openrouter")
    monkeypatch.setenv("OPENROUTER_API_KEY", "unit-test-key")
    monkeypatch.setenv("OPENROUTER_MODEL", "openrouter/free")
    monkeypatch.setenv("NEOTRIX_AI_RETRIES", "0")
    monkeypatch.setattr(ai_provider, "_provider_override", None)
    monkeypatch.setattr(ai_provider, "_catalog", (float("inf"), [{"id": "free/model:free", "context_length": 1000,
        "supported_parameters": []}]))

    def timeout(*_args, **_kwargs):
        raise httpx.ReadTimeout("private upstream endpoint")

    monkeypatch.setattr(httpx, "post", timeout)
    with pytest.raises(ai_provider.AIProviderError, match="timed out"):
        ai_provider.infer("Evidence", engine="test", use_cache=False)
    assert "private upstream endpoint" not in str(ai_provider.status())
