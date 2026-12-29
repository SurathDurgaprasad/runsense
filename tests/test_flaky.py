from helpers import make_run, series

from runsense.flaky import compute_flakiness, quarantine_list


def test_stable_pass_and_stable_fail_are_not_flaky():
    info = compute_flakiness(series("a::stable", "PPPPP") + [])
    assert not info["a::stable"].is_flaky and info["a::stable"].score == 0
    info = compute_flakiness(series("a::broken", "FFFFF"))
    assert not info["a::broken"].is_flaky


def test_single_transition_is_a_regression_not_flakiness():
    info = compute_flakiness(series("a::regressed", "PPPFF"))["a::regressed"]
    assert info.flips == 1
    assert not info.is_flaky


def test_frequent_flips_above_threshold_are_flaky():
    info = compute_flakiness(series("a::flip", "PFPFP"))["a::flip"]
    assert info.flips == 4
    assert info.flip_rate == 1.0
    assert info.is_flaky and info.score == 1.0
    assert any("flips" in r for r in info.reasons)


def test_flip_threshold_is_configurable():
    runs = series("a::rare", "PPPPPFPPPPPPPFPPPPPP")  # 4 flips / 19 transitions = 0.21
    assert not compute_flakiness(runs, flip_threshold=0.3)["a::rare"].is_flaky
    assert compute_flakiness(runs, flip_threshold=0.2)["a::rare"].is_flaky


def test_pass_and_fail_on_same_commit_and_config_is_flaky():
    runs = series("a::same", "PF", commits="xx")
    info = compute_flakiness(runs)["a::same"]
    assert info.mixed_groups == 1 and info.is_flaky
    assert any("same commit" in r for r in info.reasons)


def test_same_commit_but_different_config_is_not_mixed():
    r1 = make_run(0, {"a::cfg": "P"}, commit="x", config="linux")
    r2 = make_run(1, {"a::cfg": "F"}, commit="x", config="windows")
    assert compute_flakiness([r1, r2])["a::cfg"].mixed_groups == 0


def test_pass_after_retry_and_playwright_flaky_status_count():
    info = compute_flakiness(series("a::retry", "PPKPP"))["a::retry"]
    assert info.retry_passes == 1 and info.is_flaky
    assert info.score == 0.2
    assert any("retry" in r for r in info.reasons)


def test_skips_are_ignored():
    info = compute_flakiness(series("a::skip", "PSPSP"))["a::skip"]
    assert info.runs == 3 and not info.is_flaky


def test_quarantine_list_sorted_by_score_and_filtered():
    runs = [make_run(i, {"t::flip": f, "t::retry": r, "t::ok": "P"})
            for i, (f, r) in enumerate(zip("PFPFPF", "PKPPPP"))]
    q = quarantine_list(compute_flakiness(runs), min_score=0.1)
    assert [x.test_id for x in q] == ["t::flip", "t::retry"]
    assert quarantine_list(compute_flakiness(runs), min_score=0.5)[0].test_id == "t::flip"
    assert len(quarantine_list(compute_flakiness(runs), min_score=0.5)) == 1


def test_single_failure_blip_is_not_flaky_by_flips_alone():
    info = compute_flakiness(series("a::blip", "PPFPPP"))["a::blip"]
    assert info.flips == 2
    assert not info.is_flaky
