from pathlib import Path
from runsense.parsers import parse_file, detect_format
from runsense.model import Status

FX = Path(__file__).parent / "fixtures"


def test_detects_each_format():
    assert detect_format(FX / "junit_basic.xml") == "junit"
    assert detect_format(FX / "playwright_basic.json") == "playwright"
    assert detect_format(FX / "pytest_report.json") == "pytest-json"
    assert detect_format(FX / "eggplant_LogFile.txt") == "eggplant"


def test_junit_maps_failure_error_skip_and_pass():
    results = parse_file(FX / "junit_basic.xml", run_id="r1")
    by_name = {r.name: r for r in results}
    assert by_name["test_add_item"].status is Status.PASSED
    assert by_name["test_apply_coupon"].status is Status.FAILED
    assert by_name["test_pay_upi"].status is Status.ERROR
    assert by_name["test_pay_card"].status is Status.SKIPPED
    assert "coupon-apply" in by_name["test_apply_coupon"].message
    assert "line 42" in by_name["test_apply_coupon"].trace
    assert by_name["test_apply_coupon"].test_id == "checkout.CartTest::test_apply_coupon"
    assert all(r.run_id == "r1" for r in results)


def test_playwright_flattens_nested_suites_and_keeps_retries():
    results = parse_file(FX / "playwright_basic.json", run_id="r1")
    ids = {r.test_id for r in results}
    assert "login.spec.ts > sso > google sso redirect [firefox]" in ids
    login = [r for r in results if r.name == "user can log in"]
    assert len(login) == 1
    assert login[0].status is Status.PASSED
    assert login[0].retries_failed == 1
    assert "toBeVisible" in login[0].message
    sso = next(r for r in results if r.name == "google sso redirect")
    assert sso.status is Status.FAILED
    assert "ERR_CONNECTION_REFUSED" in sso.message


def test_pytest_json_uses_crash_message():
    results = parse_file(FX / "pytest_report.json", run_id="r1")
    failed = next(r for r in results if r.status is Status.FAILED)
    assert failed.test_id == "tests/api/test_orders.py::test_order_total"
    assert failed.message == "AssertionError: assert 1499.0 == 1529.0"
    assert "tests/api/test_orders.py:31" in failed.trace


def test_eggplant_log_gives_one_result_per_script():
    results = parse_file(FX / "eggplant_LogFile.txt", run_id="r1")
    assert len(results) == 1
    r = results[0]
    assert r.name == "Smoke_Login"
    assert r.status is Status.FAILED
    assert "Image Not Found: SignInBanner" in r.message


def test_unknown_file_raises_clear_error(tmp_path):
    p = tmp_path / "notes.txt"
    p.write_text("hello")
    import pytest
    with pytest.raises(ValueError, match="Unrecognised"):
        parse_file(p, run_id="r1")


def test_malformed_xml_raises_value_error_not_crash(tmp_path):
    import pytest
    p = tmp_path / "bad.xml"
    p.write_text('<testsuite><testcase name="a"><failure message="x"y"/></testcase></testsuite>')
    with pytest.raises(ValueError, match="bad.xml"):
        parse_file(p, run_id="r1")
