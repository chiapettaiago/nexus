from types import SimpleNamespace
from unittest.mock import patch

import pytest

from nexus.core import AnthropicProvider, MockProvider, OpenAIProvider


class Stream:
    def __init__(self, events, final):
        self.events = events
        self.final = final
        self.closed = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.closed = True

    def __iter__(self):
        return iter(self.events)

    @property
    def text_stream(self):
        return iter(self.events)

    def get_final_response(self):
        return self.final

    def get_final_message(self):
        return self.final


def test_openai_stream(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    usage = SimpleNamespace(input_tokens=5, output_tokens=2, input_tokens_details=SimpleNamespace(cached_tokens=0))
    final = SimpleNamespace(output_text="Olá!", usage=usage, status="completed")
    stream = Stream([SimpleNamespace(type="response.output_text.delta", delta="Olá"),
                     SimpleNamespace(type="response.output_text.delta", delta="!")], final)
    client = SimpleNamespace(responses=SimpleNamespace(stream=lambda **kwargs: stream))
    chunks = []
    with patch("openai.OpenAI", return_value=client):
        result = OpenAIProvider().complete("model", [{"role": "user", "content": "x"}], chunks.append)
    assert chunks == ["Olá", "!"] and result.text == "Olá!" and result.usage.output_tokens == 2
    assert stream.closed


def test_stream_interrupted_closes(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    stream = Stream([SimpleNamespace(type="response.output_text.delta", delta="x")], None)
    client = SimpleNamespace(responses=SimpleNamespace(stream=lambda **kwargs: stream))
    def cancel(_):
        raise KeyboardInterrupt
    with patch("openai.OpenAI", return_value=client), pytest.raises(KeyboardInterrupt):
        OpenAIProvider().complete("model", [{"role": "user", "content": "x"}], cancel)
    assert stream.closed


def test_anthropic_stream(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    usage = SimpleNamespace(input_tokens=4, output_tokens=2, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    final = SimpleNamespace(content=[SimpleNamespace(type="text", text="Olá!")], usage=usage)
    stream = Stream(["Olá", "!"], final)
    client = SimpleNamespace(messages=SimpleNamespace(stream=lambda **kwargs: stream))
    chunks = []
    with patch("anthropic.Anthropic", return_value=client):
        result = AnthropicProvider().complete("model", [{"role": "user", "content": "x"}], chunks.append)
    assert chunks == ["Olá", "!"] and result.text == "Olá!" and stream.closed


def test_mock_stream():
    chunks = []
    result = MockProvider().complete("mock", [{"role": "user", "content": "oi"}], chunks.append)
    assert chunks == [result.text]
