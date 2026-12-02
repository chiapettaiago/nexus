from types import SimpleNamespace
from unittest.mock import patch

from nexus.core import AnthropicProvider, OpenAIProvider, Store, Usage, select_history


def test_history_limit_keeps_recent_turns():
    history = [{"role": role, "content": str(i)} for i, role in enumerate(["user", "assistant"] * 3)]
    assert select_history(history, None) == history
    assert select_history(history, 1) == history[-2:]
    assert select_history(history, 0) == []
    assert len(history) == 6


def test_session_usage_and_deletion(tmp_path):
    store = Store(tmp_path / "test.db")
    session = store.create("/workspace")
    store.add_usage(session, Usage(input_tokens=100, output_tokens=20, cached_input_tokens=30))
    store.add_usage(session, None)
    assert store.usage_summary(session) == (2, 1, 100, 20, 30)
    assert store.delete(session)
    assert store.usage_summary(session) == (0, 0, 0, 0, 0)
    store.close()


def test_provider_usage_conversion(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "unused")
    openai_usage = SimpleNamespace(input_tokens=100, output_tokens=12,
                                   input_tokens_details=SimpleNamespace(cached_tokens=40))
    response = SimpleNamespace(output_text="ok", usage=openai_usage)
    client = SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: response))
    with patch("openai.OpenAI", return_value=client):
        result = OpenAIProvider().complete("model", [{"role": "user", "content": "x"}])
    assert result.usage == Usage(input_tokens=100, output_tokens=12, cached_input_tokens=40)
    anthropic_usage = SimpleNamespace(input_tokens=50, output_tokens=10,
                                      cache_read_input_tokens=30, cache_creation_input_tokens=20)
    response = SimpleNamespace(content=[SimpleNamespace(type="text", text="ok")], usage=anthropic_usage)
    client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: response))
    with patch("anthropic.Anthropic", return_value=client):
        result = AnthropicProvider().complete("model", [{"role": "user", "content": "x"}])
    assert result.usage == Usage(input_tokens=100, output_tokens=10, cached_input_tokens=30)
