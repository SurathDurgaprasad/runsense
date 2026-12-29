from pathlib import Path

import pytest

from runsense.model import Status
from runsense.parsers import ParseError, detect_format, parse_file


def _by_name(run):
    return {r.name: r for r in run.results}


# ---------------------------------------------------------------- detection

@pytest.mark.parametrize("name,fmt", [
    ("junit_surefire.xml", "junit"),
    ("junit_pytest.xml", "junit"),
    ("junit_nested.xml", "junit"),
    ("playwright_report.json", "playwright"),
    ("pytest_report.json", "pytest-json"),
    ("eggplant/LarkspurDesktop.suite/Results/Login/RunHistory.csv", "eggplant-csv"),
    ("eggplant/LarkspurDesktop.suite/Results/Login/20261219_101503/LogFile.txt", "eggplant-log"),
])
def test_detect_format(parsers_dir, name, fmt):
    assert detect_format(parsers_dir / name) == fmt


def test_unknown_or_broken_files_raise_parse_error(tmp_path):
    bad = tmp_path / "broken.xml"
    bad.write_text("<testsuite><testcase name='x'>", encoding="utf-8")
    with pytest.raises(ParseError):
        parse_file(bad)
    other = tmp_path / "data.json"
    other.write_text('{"hello": 1}', encoding="utf-8")
    with pytest.raises(ParseError):
        parse_file(other)
    with pytest.raises(ParseError):
        parse_file(tmp_path / "missing.xml")


# ---------------------------------------------------------------- junit

def test_surefire_statuses_retries_and_metadata(parsers_dir):
    [run] = parse_file(parsers_dir / "junit_surefire.xml")
    assert run.run_id == "ci-2001"
    assert run.commit == "4be1f0c"
    assert run.branch == "main"
    assert run.timestamp.startswith("2026-12-20T10:15:02")
    t = _by_name(run)
    assert len(t) == 6
    assert t["addsItemToEmptyCart"].status == Status.PASSED
    disc = t["appliesPercentageDiscount"]
    assert disc.status == Status.FAILED
    assert disc.message == "expected:<90.00> but was:<89.99>"
    assert "CartServiceTest.java:74" in disc.stack_trace
    assert disc.test_id == "com.larkspur.cart.CartServiceTest::appliesPercentageDiscount"
    assert disc.suite == "com.larkspur.cart.CartServiceTest"
    assert disc.source_format == "junit"
    assert t["loadsCartFromRedis"].status == Status.ERROR
    assert t["mergesGuestCartOnLogin"].status == Status.SKIPPED
    assert t["mergesGuestCartOnLogin"].message == "Disabled until LARK-412 is fixed"
    flaky = t["recalculatesTaxOnAddressChange"]
    assert flaky.status == Status.FLAKY and flaky.retries == 1
    assert "Read timed out" in flaky.message
    rerun = t["expiresStaleCarts"]
    assert rerun.status == Status.FAILED and rerun.retries == 2
    assert t["addsItemToEmptyCart"].duration == pytest.approx(0.112)


def test_pytest_junitxml_variant(parsers_dir):
    [run] = parse_file(parsers_dir / "junit_pytest.xml")
    assert run.run_id == "ci-2001" and run.config == "py3.12-linux"
    t = _by_name(run)
    assert len(t) == 5
    total = t["test_order_total_includes_shipping"]
    assert total.file == "tests/api/test_orders.py"
    assert total.status == Status.FAILED
    assert total.message.startswith("AssertionError: assert 1049 == 1099")
    refund = t["test_refund_order"]
    assert refund.status == Status.ERROR and refund.phase == "setup"
    assert t["test_search_by_sku[TEE-404]"].status == Status.SKIPPED
    assert run.timestamp.startswith("2026-12-20T10:20:11")


def test_nested_testsuites_are_flattened(parsers_dir):
    [run] = parse_file(parsers_dir / "junit_nested.xml")
    t = _by_name(run)
    assert set(t) == {"ChargesVisa", "RejectsExpiredCard", "QuotesNextDay", "QuotesInternational"}
    failed = t["RejectsExpiredCard"]
    assert failed.status == Status.FAILED
    # no message attribute: first line of the body is used
    assert failed.message.startswith("Assert.AreEqual failed. Expected:<Declined>")
    assert failed.file == "src/test/payments/CardTests.cs"
    assert t["QuotesInternational"].status == Status.SKIPPED
    assert run.run_id is None


# ---------------------------------------------------------------- playwright

def test_playwright_flaky_retries_attachments(parsers_dir):
    [run] = parse_file(parsers_dir / "playwright_report.json")
    assert run.run_id == "ci-2001" and run.commit == "4be1f0c"
    assert run.timestamp.startswith("2026-12-20T10:30:58")
    ids = {r.test_id: r for r in run.results}
    assert len(ids) == 5
    flaky = ids["checkout.spec.ts::Checkout > guest can pay with card [chromium]"]
    assert flaky.status == Status.FLAKY
    assert flaky.retries == 1
    assert "\x1b" not in flaky.message and flaky.message.startswith("TimeoutError: locator.click")
    assert any(a.endswith("trace.zip") for a in flaky.attachments)
    assert flaky.suite == "checkout.spec.ts > Checkout"
    assert flaky.file == "checkout.spec.ts"
    assert ids["checkout.spec.ts::Checkout > guest can pay with card [webkit]"].status == Status.PASSED
    conf = ids["checkout.spec.ts::Checkout > shows order confirmation number [chromium]"]
    assert conf.status == Status.FAILED and conf.retries == 2
    assert len(conf.attachments) == 2
    assert conf.duration == pytest.approx(2.301 + 2.25 + 2.275)
    assert ids["checkout.spec.ts::Checkout > applies gift card [chromium]"].status == Status.SKIPPED
    timed = ids["search.spec.ts::finds mugs [chromium]"]
    assert timed.status == Status.FAILED and "Test timeout of 15000ms" in timed.message


# ---------------------------------------------------------------- pytest-json-report

def test_pytest_json_report(parsers_dir):
    [run] = parse_file(parsers_dir / "pytest_report.json")
    assert run.run_id == "ci-2001" and run.commit == "4be1f0c" and run.config == "py3.12-linux"
    assert run.timestamp.startswith("2026-12-20T")
    ids = {r.test_id: r for r in run.results}
    assert len(ids) == 6
    typo = ids["tests/test_ranking.py::test_typo_tolerance[mugg]"]
    assert typo.status == Status.FAILED
    assert typo.message == "AssertionError: assert 'tee-404' == 'mug-001'"
    assert "tests/test_ranking.py:36" in typo.stack_trace
    assert typo.file == "tests/test_ranking.py"
    assert typo.name == "test_typo_tolerance[mugg]"
    err = ids["tests/test_indexer.py::TestIndexer::test_reindex_catalog"]
    assert err.status == Status.ERROR and err.phase == "setup"
    assert err.suite == "tests/test_indexer.py::TestIndexer"
    assert ids["tests/test_indexer.py::TestIndexer::test_partial_update"].status == Status.SKIPPED
    rerun = ids["tests/test_suggest.py::test_autocomplete_latency"]
    assert rerun.status == Status.FLAKY and rerun.retries == 1
    assert "812ms" in rerun.message
    assert ids["tests/test_suggest.py::test_handles_emoji"].status == Status.SKIPPED


# ---------------------------------------------------------------- eggplant

def test_eggplant_run_history_csv_one_run_per_row(parsers_dir):
    path = parsers_dir / "eggplant/LarkspurDesktop.suite/Results/Login/RunHistory.csv"
    runs = parse_file(path)
    assert len(runs) == 3
    statuses = [r.results[0].status for r in runs]
    assert statuses == [Status.PASSED, Status.FAILED, Status.PASSED]
    failed = runs[1].results[0]
    assert failed.test_id == "LarkspurDesktop/Login"
    assert failed.suite == "LarkspurDesktop"
    assert failed.name == "Login"
    assert failed.duration == 72.0
    # message pulled from the referenced LogFile.txt
    assert failed.message == "Image Not Found: WelcomeBanner (searched for 10.0 seconds)"
    assert "Error" in failed.stack_trace
    assert runs[1].timestamp.startswith("2026-12-19T10:15:03")
    assert runs[1].run_id.startswith("eggplant-")


def test_eggplant_csv_error_status_and_runid_column(parsers_dir):
    path = parsers_dir / "eggplant/LarkspurDesktop.suite/Results/PlaceOrder/RunHistory.csv"
    runs = parse_file(path)
    assert [r.run_id for r in runs] == ["ci-2000", "ci-2001"]
    first = runs[0].results[0]
    assert first.status == Status.ERROR
    assert first.message.startswith("Connection to SUT failed")


def test_eggplant_logfile_parsed_on_its_own(parsers_dir):
    path = parsers_dir / "eggplant/LarkspurDesktop.suite/Results/Login/20261219_101503/LogFile.txt"
    [run] = parse_file(path)
    [r] = run.results
    assert r.status == Status.FAILED
    assert r.name == "Login"
    assert r.test_id == "LarkspurDesktop/Login"
    assert r.duration == pytest.approx(72.0)
    assert r.source_format == "eggplant"
