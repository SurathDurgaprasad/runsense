from helpers import make_run

from runsense.analysis import analyze
from runsense.baseline import Baseline

NET = "requests.exceptions.ConnectionError: HTTPConnectionPool(host='10.0.0.{n}', port=8080): Connection refused"


def _current():
    msgs = {
        "api::a": NET.format(n=1),
        "api::b": NET.format(n=2),
        "api::c": NET.format(n=3),
        "ui::login": "AssertionError: assert 'Welcome' == 'Welcom'",
    }
    return make_run(5, {"api::a": "F", "api::b": "F", "api::c": "E", "ui::login": "F", "ui::ok": "P",
                        "ui::skip": "S", "ui::retry": "K"}, messages=msgs)


def test_clusters_group_by_normalised_signature_and_rank_by_impact():
    result = analyze([_current()])
    assert len(result.clusters) == 2
    top = result.clusters[0]
    assert top.category == "network"
    assert sorted(top.test_ids) == ["api::a", "api::b", "api::c"]
    assert top.occurrences == 3
    assert top.suspected_owner == "infra"
    assert top.next_steps
    assert top.impact > result.clusters[1].impact
    assert result.clusters[1].category == "assertion"
    assert result.clusters[1].suspected_owner == "product"


def test_summary_counts_and_pass_rate():
    s = analyze([_current()]).summary
    assert s["tests"] == 7
    assert s["failed"] == 3 and s["error"] == 1 and s["skipped"] == 1 and s["flaky"] == 1 and s["passed"] == 1
    assert s["pass_rate"] == round(2 / 6, 4)
    assert s["clusters"] == 2


def test_without_history_or_baseline_all_failures_are_new():
    result = analyze([_current()])
    assert {f["test_id"] for f in result.new_failures} == {"api::a", "api::b", "api::c", "ui::login"}
    assert result.known_failures == []


def test_history_marks_previously_failing_tests_as_known():
    prev = make_run(1, {"ui::login": "F", "api::a": "P"},
                    messages={"ui::login": "AssertionError: assert 'Welcome' == 'Welcom'"})
    result = analyze([_current()], history=[prev])
    assert "ui::login" in {f["test_id"] for f in result.known_failures}
    assert "ui::login" not in {f["test_id"] for f in result.new_failures}
    login_cluster = next(c for c in result.clusters if "ui::login" in c.test_ids)
    assert not login_cluster.is_new
    assert login_cluster.runs_affected == 2


def test_baseline_marks_known_failures_by_signature():
    base = Baseline([{"test_id": "other::x", "signature": analyze([_current()]).clusters[0].signature}])
    result = analyze([_current()], baseline=base)
    assert {f["test_id"] for f in result.new_failures} == {"ui::login"}


def test_latest_result_per_test_is_current_across_input_runs():
    old = make_run(1, {"t::fixed": "F", "t::broke": "P"})
    new = make_run(2, {"t::fixed": "P", "t::broke": "F"})
    result = analyze([old, new])
    assert {f["test_id"] for f in result.new_failures} == {"t::broke"}
    assert result.summary["runs_analyzed"] == 2


def test_flaky_and_quarantine_from_history_plus_inputs():
    hist = [make_run(i, {"t::flip": "PF"[i % 2], "t::ok": "P"}) for i in range(4)]
    cur = make_run(4, {"t::flip": "F", "t::ok": "P"})
    result = analyze([cur], history=hist)
    assert [f.test_id for f in result.flaky] == ["t::flip"]
    assert [q.test_id for q in result.quarantine] == ["t::flip"]
    flip_fail = next(f for f in result.new_failures + result.known_failures if f["test_id"] == "t::flip")
    assert flip_fail["is_flaky"]


def test_trends_cover_history_and_inputs_in_time_order():
    hist = [make_run(i, {"t::a": "P", "t::b": "F"}) for i in range(3)]
    result = analyze([make_run(3, {"t::a": "P", "t::b": "P"})], history=hist)
    assert [t["run_id"] for t in result.trends] == ["run-0", "run-1", "run-2", "run-3"]
    assert result.trends[-1]["pass_rate"] == 1.0 and result.trends[0]["pass_rate"] == 0.5


def test_to_dict_is_json_serialisable():
    import json
    json.dumps(analyze([_current()]).to_dict())


def test_previous_failure_with_a_different_signature_is_a_new_failure_mode():
    prev = make_run(1, {"t::x": "F"}, messages={"t::x": "TimeoutError: service did not become healthy"})
    cur = make_run(2, {"t::x": "F"}, messages={"t::x": "AssertionError: assert 'a' == 'b'"})
    result = analyze([cur], history=[prev])
    assert [f["test_id"] for f in result.new_failures] == ["t::x"]
