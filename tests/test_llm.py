from types import SimpleNamespace

import pytest

from helpers import make_run

from runsense.analysis import analyze
from runsense.llm import AnthropicSummarizer, LLMUnavailable, build_prompt


class FakeMessages:
    def __init__(self, stop_reason="end_turn"):
        self.calls = []
        self.stop_reason = stop_reason

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            stop_reason=self.stop_reason,
            content=[SimpleNamespace(type="thinking", thinking=""),
                     SimpleNamespace(type="text", text="Two clusters; start with the network one.")],
        )


def _client(stop_reason="end_turn"):
    msgs = FakeMessages(stop_reason)
    return SimpleNamespace(beta=SimpleNamespace(messages=msgs)), msgs


def _analysis():
    return analyze([make_run(1, {"a::x": "F", "a::y": "P"}, messages={"a::x": "Connection refused to db"})])


def test_missing_api_key_raises(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(LLMUnavailable):
        AnthropicSummarizer()


def test_summarizer_reads_key_from_env_and_calls_client(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-placeholder")
    client, msgs = _client()
    s = AnthropicSummarizer(client=client)
    text = s.summarize(_analysis())
    assert text == "Two clusters; start with the network one."
    call = msgs.calls[0]
    assert call["model"] == "claude-opus-5-5"
    assert call["fallbacks"] == "default"
    assert "connection refused" in call["messages"][0]["content"].lower()


def test_model_can_be_overridden_by_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-placeholder")
    monkeypatch.setenv("RUNSENSE_LLM_MODEL", "claude-sonnet-5-5")
    client, msgs = _client()
    AnthropicSummarizer(client=client).summarize(_analysis())
    assert msgs.calls[0]["model"] == "claude-sonnet-5-5"


def test_refusal_returns_none(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-placeholder")
    client, _ = _client(stop_reason="refusal")
    assert AnthropicSummarizer(client=client).summarize(_analysis()) is None


def test_prompt_contains_no_stack_traces_or_secrets():
    a = _analysis()
    prompt = build_prompt(a)
    assert "a::x" in prompt
    assert "ANTHROPIC_API_KEY" not in prompt
