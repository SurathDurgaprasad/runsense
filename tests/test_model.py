from runsense.model import TestResult, Status, Run


def test_status_failure_helpers():
    assert Status.FAILED.is_failure and Status.ERROR.is_failure
    assert not Status.PASSED.is_failure and not Status.FLAKY.is_failure
    assert Status.FLAKY.is_pass and Status.PASSED.is_pass


def test_result_round_trips_to_dict():
    r = TestResult(
        suite="cart", test_id="cart::adds_item", name="adds_item", file="cart_test.py",
        status=Status.FAILED, duration=1.25, message="boom", stack_trace="trace",
        retries=1, run_id="ci-1", timestamp="2026-12-20T10:00:00+00:00",
    )
    d = r.to_dict()
    assert d["status"] == "failed"
    assert TestResult.from_dict(d) == r


def test_run_merges_results_and_counts():
    run = Run(run_id="ci-1", timestamp="2026-12-20T10:00:00+00:00", commit="abc", config="linux")
    run.results.append(TestResult(suite="s", test_id="a", name="a", status=Status.PASSED, run_id="ci-1"))
    run.results.append(TestResult(suite="s", test_id="b", name="b", status=Status.FAILED, run_id="ci-1"))
    assert run.counts() == {"passed": 1, "failed": 1, "error": 0, "skipped": 0, "flaky": 0, "total": 2}
