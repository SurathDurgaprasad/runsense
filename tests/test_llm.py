import json
from types import SimpleNamespace

from runsense.analysis import analyse
from runsense.llm import build_cluster_prompt, enrich, RESPONSE_SCHEMA, ai_available
from tests.helpers import r


def _analysis():
    return analyse([r("a::t1", "F", "r1", "TimeoutError: waited 30000ms for '#pay'"),
                    r("a::t2", "F", "r1", "TimeoutError: waited 9000ms for '#pay'")])


def test_prompt_contains_evidence_and_no_secrets_placeholder():
    c = _analysis().clusters[0]
    c.sample_trace = "Authorization: Bearer abc.def.ghi\nat pay.spec.ts:12"
    p = build_cluster_prompt(c, history_hint="failed in 1 of 1 runs")
    assert "TimeoutError" in p["user"]
    assert "a::t1" in p["user"] and "failed in 1 of 1 runs" in p["user"]
    assert "abc.def.ghi" not in p["user"]  # tokens are redacted before leaving the machine
    assert "untrusted" in p["system"].lower()


def test_schema_is_strict_object():
    assert RESPONSE_SCHEMA["additionalProperties"] is False
    assert set(RESPONSE_SCHEMA["required"]) >= {"summary", "likely_cause", "suggested_fix", "confidence", "category"}


class FakeMessages:
    def __init__(self, payload, stop="end_turn"):
        self.payload, self.stop, self.calls = payload, stop, []

    def create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason=self.stop,
                               content=[SimpleNamespace(type="text", text=json.dumps(self.payload))])


def _client(payload, stop="end_turn"):
    m = FakeMessages(payload, stop)
    return SimpleNamespace(beta=SimpleNamespace(messages=m)), m


def test_enrich_attaches_ai_result_and_uses_structured_output():
    payload = {"summary": "Pay button slow to render", "category": "timeout", "likely_cause": "x",
               "suggested_fix": "y", "confidence": 0.7, "owner_hint": "frontend", "is_test_problem": False}
    client, m = _client(payload)
    a = _analysis()
    n = enrich(a, client=client, max_clusters=5)
    assert n == 1
    assert a.clusters[0].ai["summary"] == "Pay button slow to render"
    assert a.clusters[0].headline == "Pay button slow to render"
    kw = m.calls[0]
    assert kw["output_config"]["format"]["type"] == "json_schema"
    assert kw["model"]


def test_enrich_keeps_rule_result_when_model_declines():
    client, _ = _client({}, stop="refusal")
    a = _analysis()
    assert enrich(a, client=client) == 0
    assert a.clusters[0].ai is None


def test_ai_unavailable_without_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    assert ai_available() is False
