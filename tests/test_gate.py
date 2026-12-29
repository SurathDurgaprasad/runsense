from helpers import make_run

from runsense.analysis import analyze
from runsense.baseline import Baseline
from runsense.gate import evaluate_gate


def _analysis(baseline=None):
    hist = [make_run(i, {"t::flip": "PF"[i % 2], "t::known": "F", "t::ok": "P"}) for i in range(4)]
    cur = make_run(4, {"t::flip": "F", "t::known": "F", "t::ok": "P", "t::new": "F"})
    return analyze([cur], history=hist, baseline=baseline)


def test_gate_fails_on_new_failures_including_flaky_by_default():
    res = evaluate_gate(_analysis(), max_new_failures=0)
    # t::flip failed before too, so only t::new is new
    assert [f["test_id"] for f in res.blocking] == ["t::new"]
    assert not res.passed and res.exit_code == 1


def test_gate_threshold_allows_some_new_failures():
    res = evaluate_gate(_analysis(), max_new_failures=1)
    assert res.passed and res.exit_code == 0


def test_ignore_flaky_drops_flaky_new_failures():
    hist = [make_run(i, {"t::flip": "PF"[i % 2]}) for i in range(4)]
    cur = make_run(4, {"t::flip": "F"})
    a = analyze([cur], history=hist, baseline=Baseline([{"test_id": "zzz"}]))
    # with no prior-failure knowledge from baseline, flip is still known from history -> make it new:
    a.new_failures = a.known_failures + a.new_failures
    a.known_failures = []
    assert not evaluate_gate(a, max_new_failures=0).passed
    res = evaluate_gate(a, max_new_failures=0, ignore_flaky=True)
    assert res.passed
    assert [f["test_id"] for f in res.ignored] == ["t::flip"]


def test_quarantined_tests_never_block():
    base = Baseline(quarantine=["t::new"])
    res = evaluate_gate(_analysis(baseline=base), max_new_failures=0)
    assert res.passed
    assert res.ignored[0]["test_id"] == "t::new"


def test_gate_result_serialises():
    d = evaluate_gate(_analysis(), max_new_failures=0).to_dict()
    assert d["passed"] is False and d["max_new_failures"] == 0 and d["new_failures"] == 1
    assert "reason" in d
