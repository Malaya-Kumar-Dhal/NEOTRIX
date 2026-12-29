from types import SimpleNamespace

import pytest
from aion import ai_provider
from pydantic import BaseModel


class Reply(BaseModel):
    answer: str


def test_missing_key_is_reported_without_inference(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    state = ai_provider.status()
    assert state["configured"] is False
    assert state["connection"] == "not_configured"
    assert state["tokens"] >= 0
    assert ai_provider.check_model()["status"] == "not_configured"


def test_structured_call_tracks_real_sdk_usage_and_caches(monkeypatch):
    monkeypatch.setenv("GROQ_ENABLED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setenv("GROQ_MODEL", "model-test")
    calls = {"completion": 0, "models": 0}

    def create(**_kwargs):
        calls["completion"] += 1
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content='{"answer":"grounded"}'))],
                               usage=SimpleNamespace(prompt_tokens=11, completion_tokens=4))

    class FakeGroq:
        def __init__(self, **_kwargs):
            self.models = SimpleNamespace(list=lambda: models_list())
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))

    def models_list():
        calls["models"] += 1
        return SimpleNamespace(data=[SimpleNamespace(id="model-test")])

    monkeypatch.setattr("groq.Groq", FakeGroq)
    first = ai_provider.infer("fixture prompt", engine="test", schema=Reply)
    second = ai_provider.infer("fixture prompt", engine="test", schema=Reply)
    assert first == Reply(answer="grounded")
    assert second == first
    assert calls["completion"] == 1
    assert ai_provider.status()["tokens"] >= 15


def test_invalid_structured_output_is_rejected(monkeypatch):
    monkeypatch.setenv("GROQ_ENABLED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setenv("GROQ_MODEL", "model-malformed")

    class FakeGroq:
        def __init__(self, **_kwargs):
            self.models = SimpleNamespace(list=lambda: SimpleNamespace(data=[SimpleNamespace(id="model-malformed")]))
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **_kw: SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"wrong": 3}'))], usage=None)))

    monkeypatch.setattr("groq.Groq", FakeGroq)
    with pytest.raises(ValueError):
        ai_provider.infer("malformed fixture", engine="test", schema=Reply, use_cache=False)


def test_rate_limit_error_is_counted_and_sanitized(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setenv("GROQ_MODEL", "model-rate")

    class RateLimitError(Exception):
        pass

    class FakeGroq:
        def __init__(self, **_kwargs):
            self.models = SimpleNamespace(list=lambda: SimpleNamespace(data=[SimpleNamespace(id="model-rate")]))
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **_kwargs: (_ for _ in ()).throw(
                RateLimitError("account-specific detail"))))

    monkeypatch.setattr("groq.Groq", FakeGroq)
    before = ai_provider.status()["rate_limited"]
    with pytest.raises(RateLimitError):
        ai_provider.infer("rate fixture", engine="test", use_cache=False)
    state = ai_provider.status()
    assert state["rate_limited"] == before + 1
    assert state["recent"][0]["error"] == "RateLimitError"
    assert "account-specific detail" not in str(state["recent"])


def test_streaming_returns_provider_chunks(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setenv("GROQ_MODEL", "model-stream")

    class FakeGroq:
        def __init__(self, **_kwargs):
            self.models = SimpleNamespace(list=lambda: SimpleNamespace(data=[SimpleNamespace(id="model-stream")]))
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **_kwargs: iter([
                SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="first "))]),
                SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content="second"))]),
            ])))

    monkeypatch.setattr("groq.Groq", FakeGroq)
    assert "".join(ai_provider.stream("stream fixture", engine="test")) == "first second"


def test_model_unavailable_prevents_chat_call(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setenv("GROQ_MODEL", "missing-model")

    class FakeGroq:
        def __init__(self, **_kwargs):
            self.models = SimpleNamespace(list=lambda: SimpleNamespace(data=[]))
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **_kwargs: pytest.fail(
                "inference must not be attempted for an unavailable model")))

    monkeypatch.setattr("groq.Groq", FakeGroq)
    assert ai_provider.check_model()["status"] == "model_unavailable"
    with pytest.raises(RuntimeError, match="model is unavailable"):
        ai_provider.infer("blocked fixture", engine="test", use_cache=False)


def test_network_failure_error_is_sanitized(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setenv("GROQ_MODEL", "model-network")

    class FakeGroq:
        def __init__(self, **_kwargs):
            self.models = SimpleNamespace(list=lambda: SimpleNamespace(data=[SimpleNamespace(id="model-network")]))
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **_kwargs: (_ for _ in ()).throw(
                ConnectionError("private endpoint detail"))))

    monkeypatch.setattr("groq.Groq", FakeGroq)
    with pytest.raises(ConnectionError):
        ai_provider.infer("network fixture", engine="test", use_cache=False)
    assert ai_provider.status()["recent"][0]["error"] == "ConnectionError"
    assert "private endpoint detail" not in str(ai_provider.status()["recent"])


def test_model_permission_failure_is_cached_and_visible_without_details(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "unit-test-secret")
    monkeypatch.setenv("GROQ_MODEL", "model-denied")
    calls = {"models": 0}

    class PermissionDeniedError(Exception):
        pass

    class FakeGroq:
        def __init__(self, **_kwargs):
            def list_models():
                calls["models"] += 1
                raise PermissionDeniedError("private organization policy detail")
            self.models = SimpleNamespace(list=list_models)

    monkeypatch.setattr("groq.Groq", FakeGroq)
    assert ai_provider.check_model()["status"] == "PermissionDeniedError"
    assert ai_provider.check_model()["status"] == "PermissionDeniedError"
    state = ai_provider.status()
    assert state["connection"] == "PermissionDeniedError"
    assert state["model_available"] is False
    assert calls["models"] == 1
    assert "private organization policy detail" not in str(state)
