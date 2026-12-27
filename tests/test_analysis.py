from runsense.analysis import analyse
from runsense.model import Status
from tests.helpers import r, history


def test_same_error_across_tests_forms_one_cluster():
    res = [
        r("a::t1", "F", "r1", "TimeoutError: waited 30000ms for '#pay'"),
        r("a::t2", "F", "r1", "TimeoutError: waited 15000ms for '#pay'"),
        r("a::t3", "F", "r1", "AssertionError: assert 1 == 2"),
        r("a::t4", "P", "r1"),
    ]
    a = analyse(res)
    sizes = sorted(len(c.tests) for c in a.clusters)
    assert sizes == [1, 2]
    assert a.clusters[0].tests == {"a::t1", "a::t2"}  # biggest first


def test_alternating_history_is_flaky_but_single_late_break_is_regression():
    res = history("x::flaky", "PFPPF") + history("x::broke", "PPPPF") + history("x::fine", "PPPPP")
    a = analyse(res, run_order=["r1", "r2", "r3", "r4", "r5"])
    flaky_ids = {f.test_id for f in a.flaky}
    assert flaky_ids == {"x::flaky"}
    assert {n.test_id for n in a.new_failures} == {"x::broke"}


def test_pass_on_retry_counts_as_flaky_even_in_one_run():
    t = r("y::retry", "P", "r1")
    t.retries_failed = 1
    a = analyse([t])
    assert [f.test_id for f in a.flaky] == ["y::retry"]
    assert a.flaky[0].retry_passes == 1


def test_failing_every_run_is_persistent():
    a = analyse(history("z::always", "FFF"), run_order=["r1", "r2", "r3"])
    assert [p.test_id for p in a.persistent] == ["z::always"]
    assert a.flaky == []


def test_run_totals_and_latest_pass_rate():
    res = history("a", "PF") + history("b", "PP")
    a = analyse(res, run_order=["r1", "r2"])
    assert a.run_totals["r2"][Status.FAILED] == 1
    assert a.latest_pass_rate == 50.0


def test_cluster_marked_new_when_only_seen_in_latest_run():
    res = [r("a", "F", "r1", "AssertionError: old"), r("a", "F", "r2", "AssertionError: old"),
           r("b", "P", "r1"), r("b", "F", "r2", "KeyError: 'price'")]
    a = analyse(res, run_order=["r1", "r2"])
    new = [c for c in a.clusters if c.is_new]
    assert len(new) == 1 and new[0].tests == {"b"}


def test_skipped_tests_are_ignored_for_flakiness():
    a = analyse(history("s", "PSP"), run_order=["r1", "r2", "r3"])
    assert a.flaky == [] and a.new_failures == []


def test_environment_outage_in_one_run_is_an_incident_not_flakiness():
    res = []
    for i in range(6):
        pattern = "PPFPP"
        for j, s in enumerate(pattern):
            res.append(r(f"api::t{i}", s, f"r{j + 1}",
                         "ConnectionRefusedError: [Errno 111] Connection refused to 10.0.0.5:8443" if s == "F" else ""))
    a = analyse(res, run_order=["r1", "r2", "r3", "r4", "r5"])
    assert a.flaky == []
    assert len(a.incidents) == 1
    inc = a.incidents[0]
    assert inc.run_id == "r3" and inc.tests == 6
    # history shows the outage run distinctly
    assert a.clusters[0].is_incident


def test_a_single_network_failure_is_not_an_incident():
    res = history("api::one", "PFPFP", "ConnectionRefusedError: refused") + \
          [x for i in range(5) for x in history(f"api::ok{i}", "PPPPP")]
    a = analyse(res, run_order=["r1", "r2", "r3", "r4", "r5"])
    assert a.incidents == []
    assert [f.test_id for f in a.flaky] == ["api::one"]


def test_clusters_hitting_latest_run_rank_above_old_outages():
    res = [r(f"api::t{i}", s, f"r{j + 1}", "ConnectionRefusedError: refused" if s == "F" else "")
           for i in range(6) for j, s in enumerate("FPP")]
    res += history("ui::coupon", "PPF", "Error: locator.click failed\n\nLocator: getByTestId('coupon-apply')")
    a = analyse(res, run_order=["r1", "r2", "r3"])
    assert a.clusters[0].tests == {"ui::coupon"}
    assert "getByTestId('coupon-apply')" in a.clusters[0].headline


def test_pass_on_retry_shows_as_R_in_history():
    t = r("y::retry", "P", "r2"); t.retries_failed = 1
    a = analyse([r("y::retry", "P", "r1"), t], run_order=["r1", "r2"])
    assert a.flaky[0].history == "PR"


def test_regressions_rank_above_long_standing_failures():
    res = (history("old::a", "FFFF", "Image Not Found: Header") + history("old::b", "FFFF", "Image Not Found: Header")
           + history("reg::gst", "PPFF", "AssertionError: assert 1499.0 == 1529.0"))
    a = analyse(res, run_order=["r1", "r2", "r3", "r4"])
    assert a.clusters[0].tests == {"reg::gst"} and a.clusters[0].has_regression
