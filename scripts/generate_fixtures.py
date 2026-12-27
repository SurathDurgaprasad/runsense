"""Generate the multi-run fixture set in fixtures/runs/ (deterministic, made-up data).

Scenario: the fictional "Larkspur" shop runs one CI pipeline (ids ci-1041 ..
ci-1046) that produces four kinds of results:

  backend/   Maven Surefire JUnit XML (cart + payments services)
  api/       pytest --junitxml (orders API)
  search/    pytest-json-report (search service)
  e2e/       Playwright JSON reporter (web shop, chromium + webkit)
  eggplant/  Eggplant Functional RunHistory.csv + LogFile.txt (store kiosk app),
             shared across runs and joined by the RunID column

Story: ci-1041 and ci-1042 build the same commit (a re-run), ci-1043 hits an
infrastructure bad day (connection refused everywhere), ci-1045 introduces a
discount rounding regression and an order-confirmation bug, ci-1046 (next
commit) adds new failures: a search-cluster outage hitting three tests, an
order-total assertion, a search timeout, a missing avatar locator and a missing Eggplant image.
Several tests are flaky (retries, flips, same-commit pass/fail).

Run:  python scripts/generate_fixtures.py
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

ROOT = Path(__file__).resolve().parent.parent / "fixtures" / "runs"
def os_down(node: int) -> str:
    """The ci-1046 search-cluster outage: same root cause, different node per test."""
    return (f"requests.exceptions.ConnectionError: HTTPConnectionPool(host='opensearch-{node}', port=9200): "
            "Max retries exceeded with url: /catalog/_search (Caused by NewConnectionError: "
            "[Errno 111] Connection refused)")


RUNS = ["ci-1041", "ci-1042", "ci-1043", "ci-1044", "ci-1045", "ci-1046"]
COMMITS = ["a1c9e02", "a1c9e02", "b7d3f41", "c2e8a90", "d4f6b13", "e9a0c57"]
DAYS = [21, 22, 23, 24, 25, 26]


def ts(i: int, minute: int = 0, second: int = 0) -> str:
    return f"2026-12-{DAYS[i]:02d}T09:{minute:02d}:{second:02d}"


# --------------------------------------------------------------------------- surefire

def surefire_case(cls: str, name: str, time: float, kind: str | None = None, msg: str = "",
                  etype: str = "", trace: str = "", reruns: int = 0) -> str:
    attrs = f'name={quoteattr(name)} classname={quoteattr(cls)} time="{time:.3f}"'
    if kind is None:
        return f"  <testcase {attrs}/>"
    if kind == "skipped":
        return f"  <testcase {attrs}>\n    <skipped message={quoteattr(msg)}/>\n  </testcase>"
    body = escape(trace or f"{etype}: {msg}")
    if kind == "flaky":
        return (f"  <testcase {attrs}>\n    <flakyFailure message={quoteattr(msg)} type={quoteattr(etype)}>\n"
                f"      <stackTrace>{body}</stackTrace>\n    </flakyFailure>\n  </testcase>")
    inner = f"    <{kind} message={quoteattr(msg)} type={quoteattr(etype)}>{body}</{kind}>"
    for _ in range(reruns):
        tag = "rerunFailure" if kind == "failure" else "rerunError"
        inner += (f"\n    <{tag} message={quoteattr(msg)} type={quoteattr(etype)}>\n"
                  f"      <stackTrace>{body}</stackTrace>\n    </{tag}>")
    return f"  <testcase {attrs}>\n{inner}\n  </testcase>"


def surefire_suite(i: int, cls: str, cases: list[str]) -> str:
    fails = sum("<failure" in c for c in cases)
    errs = sum("<error" in c for c in cases)
    skips = sum("<skipped" in c for c in cases)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<testsuite name="{cls}" time="6.120" tests="{len(cases)}" errors="{errs}" skipped="{skips}" '
        f'failures="{fails}" timestamp="{ts(i, 2)}">\n'
        "  <properties>\n"
        '    <property name="java.version" value="21.0.5"/>\n'
        f'    <property name="runsense.run_id" value="{RUNS[i]}"/>\n'
        f'    <property name="runsense.commit" value="{COMMITS[i]}"/>\n'
        '    <property name="runsense.branch" value="main"/>\n'
        '    <property name="runsense.config" value="linux-jdk21"/>\n'
        "  </properties>\n" + "\n".join(cases) + "\n</testsuite>\n"
    )


def backend(i: int) -> dict[str, str]:
    cart = "com.larkspur.cart.CartServiceTest"
    pay = "com.larkspur.payments.PaymentGatewayTest"
    c = [surefire_case(cart, "addsItemToEmptyCart", 0.104)]
    if i >= 4:
        c.append(surefire_case(cart, "appliesPercentageDiscount", 0.211, "failure",
                               "expected:<90.00> but was:<89.99>", "org.opentest4j.AssertionFailedError",
                               "org.opentest4j.AssertionFailedError: expected:<90.00> but was:<89.99>\n"
                               "\tat com.larkspur.cart.CartServiceTest.appliesPercentageDiscount(CartServiceTest.java:74)"))
    else:
        c.append(surefire_case(cart, "appliesPercentageDiscount", 0.198))
    if i == 2:
        c.append(surefire_case(cart, "loadsCartFromRedis", 2.004, "error",
                               "Unable to connect to Redis at redis-cart-7f9c:6379", "io.lettuce.core.RedisConnectionException",
                               "io.lettuce.core.RedisConnectionException: Unable to connect to Redis at redis-cart-7f9c:6379\n"
                               "Caused by: java.net.ConnectException: Connection refused"))
    else:
        c.append(surefire_case(cart, "loadsCartFromRedis", 0.320))
    if i in (1, 4):
        c.append(surefire_case(cart, "recalculatesTaxOnAddressChange", 0.731, "flaky", "Read timed out",
                               "java.net.SocketTimeoutException",
                               "java.net.SocketTimeoutException: Read timed out\n\tat com.larkspur.tax.TaxClient.quote(TaxClient.java:41)"))
    else:
        c.append(surefire_case(cart, "recalculatesTaxOnAddressChange", 0.402))
    c.append(surefire_case(cart, "expiresStaleCarts", 1.020 + i / 100, "failure",
                           f"Condition with alias 'cart {1000 + i * 37} expired' didn't complete within 1000 milliseconds",
                           "org.awaitility.core.ConditionTimeoutException", reruns=2))

    p = []
    if i == 2:
        p.append(surefire_case(pay, "chargesCard", 3.001, "error",
                               "I/O error on POST request for \"https://payments-sandbox.larkspur.test/v1/charges\": Connection refused",
                               "org.springframework.web.client.ResourceAccessException"))
    else:
        p.append(surefire_case(pay, "chargesCard", 0.612))
    if i % 2 == 1:
        p.append(surefire_case(pay, "refundsPartialAmount", 1.503, "failure",
                               "expected:<REFUNDED> but was:<PENDING>", "org.opentest4j.AssertionFailedError",
                               "org.opentest4j.AssertionFailedError: expected:<REFUNDED> but was:<PENDING>\n"
                               "\tat com.larkspur.payments.PaymentGatewayTest.refundsPartialAmount(PaymentGatewayTest.java:118)"))
    else:
        p.append(surefire_case(pay, "refundsPartialAmount", 0.988))
    p.append(surefire_case(pay, "handles3DSChallenge", 0.0, "skipped", "3DS sandbox not provisioned"))
    return {
        f"backend/TEST-{cart}.xml": surefire_suite(i, cart, c),
        f"backend/TEST-{pay}.xml": surefire_suite(i, pay, p),
    }


# --------------------------------------------------------------------------- pytest junitxml

def api(i: int) -> str:
    cls = "tests.api.test_orders.TestOrders"
    cases = [f'<testcase classname="{cls}" name="test_create_order" file="tests/api/test_orders.py" line="18" time="0.311"/>']
    if i == 5:
        cases.append(
            f'<testcase classname="{cls}" name="test_order_total_includes_shipping" file="tests/api/test_orders.py" line="42" time="0.288">'
            '<failure message="AssertionError: assert 1049 == 1099">def test_order_total_includes_shipping(api):\n'
            "        order = api.create_order(items=[SKU_MUG], ship_to=UK)\n"
            "&gt;       assert order.total_cents == 1099\nE       AssertionError: assert 1049 == 1099\n\n"
            "tests/api/test_orders.py:47: AssertionError</failure></testcase>")
    else:
        cases.append(f'<testcase classname="{cls}" name="test_order_total_includes_shipping" file="tests/api/test_orders.py" line="42" time="0.270"/>')
    if i == 2:
        cases.append(
            f'<testcase classname="{cls}" name="test_refund_order" file="tests/api/test_orders.py" line="60" time="0.002">'
            '<error message="failed on setup with &quot;psycopg.OperationalError: connection to server at &quot;10.0.4.12&quot;, '
            'port 5432 failed: Connection refused&quot;">tests/conftest.py:31: OperationalError</error></testcase>')
    else:
        cases.append(f'<testcase classname="{cls}" name="test_refund_order" file="tests/api/test_orders.py" line="60" time="0.402"/>')
    if i == 1:
        cases.append(
            f'<testcase classname="{cls}" name="test_list_orders_paginates" file="tests/api/test_orders.py" line="77" time="0.510">'
            '<failure message="AssertionError: assert 20 == 25">E       AssertionError: assert 20 == 25\n'
            "tests/api/test_orders.py:84: AssertionError</failure></testcase>")
    else:
        cases.append(f'<testcase classname="{cls}" name="test_list_orders_paginates" file="tests/api/test_orders.py" line="77" time="0.480"/>')
    if i == 5:
        cases.append('<testcase classname="tests.api.test_search" name="test_search_by_sku[MUG-001]" file="tests/api/test_search.py" '
                     f'line="9" time="3.020"><failure message={quoteattr(os_down(2))}>tests/api/test_search.py:14: ConnectionError</failure></testcase>')
    else:
        cases.append('<testcase classname="tests.api.test_search" name="test_search_by_sku[MUG-001]" file="tests/api/test_search.py" line="9" time="0.141"/>')
    fails = sum("<failure" in c for c in cases)
    errs = sum("<error" in c for c in cases)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n<testsuites name="pytest tests">\n'
        f'  <testsuite name="pytest" errors="{errs}" failures="{fails}" skipped="0" tests="{len(cases)}" time="1.6" '
        f'timestamp="{ts(i, 5)}.000000+00:00" hostname="ci-agent-0{i + 1}">\n'
        "    <properties>\n"
        f'      <property name="runsense.run_id" value="{RUNS[i]}"/>\n'
        f'      <property name="runsense.commit" value="{COMMITS[i]}"/>\n'
        '      <property name="runsense.config" value="py3.12-linux"/>\n'
        "    </properties>\n    " + "\n    ".join(cases) + "\n  </testsuite>\n</testsuites>\n"
    )


# --------------------------------------------------------------------------- pytest-json-report

def pj_entry(nodeid: str, outcome: str, call: dict | None = None, setup: dict | None = None, lineno: int = 1) -> dict:
    e = {"nodeid": nodeid, "lineno": lineno, "outcome": outcome, "keywords": [nodeid.split("::")[-1]],
         "setup": setup or {"duration": 0.001, "outcome": "passed"},
         "teardown": {"duration": 0.0004, "outcome": "passed"}}
    if call is not None:
        e["call"] = call
    return e


def search(i: int) -> str:
    if i == 5:
        tests = [pj_entry("tests/test_ranking.py::test_exact_match_ranks_first", "failed", {
            "duration": 3.01, "outcome": "failed",
            "crash": {"path": "tests/test_ranking.py", "lineno": 15, "message": os_down(0)},
            "longrepr": f"tests/test_ranking.py:15: in test_exact_match_ranks_first\nE   {os_down(0)}"}, lineno=12)]
    else:
        tests = [pj_entry("tests/test_ranking.py::test_exact_match_ranks_first", "passed",
                          {"duration": 0.15, "outcome": "passed"}, lineno=12)]
    tests.append(pj_entry("tests/test_ranking.py::test_typo_tolerance[mugg]", "failed", {
        "duration": 0.231, "outcome": "failed",
        "crash": {"path": "tests/test_ranking.py", "lineno": 36, "message": "AssertionError: assert 'tee-404' == 'mug-001'"},
        "longrepr": "query = 'mugg'\n>       assert search(query)[0].sku == 'mug-001'\nE       AssertionError: assert 'tee-404' == 'mug-001'\n\ntests/test_ranking.py:36: AssertionError",
    }, lineno=30))
    if i == 2:
        tests.append(pj_entry("tests/test_indexer.py::TestIndexer::test_reindex_catalog", "error", setup={
            "duration": 5.002, "outcome": "failed",
            "crash": {"path": "tests/conftest.py", "lineno": 22, "message": "TimeoutError: opensearch did not become healthy within 5s"},
            "longrepr": "tests/conftest.py:22: TimeoutError: opensearch did not become healthy within 5s"}, lineno=8))
    elif i == 5:
        tests.append(pj_entry("tests/test_indexer.py::TestIndexer::test_reindex_catalog", "failed", {
            "duration": 3.02, "outcome": "failed",
            "crash": {"path": "tests/test_indexer.py", "lineno": 11, "message": os_down(1)},
            "longrepr": f"tests/test_indexer.py:11: in test_reindex_catalog\nE   {os_down(1)}"}, lineno=8))
    else:
        tests.append(pj_entry("tests/test_indexer.py::TestIndexer::test_reindex_catalog", "passed",
                              {"duration": 1.4, "outcome": "passed"}, lineno=8))
    lat = "tests/test_suggest.py::test_autocomplete_latency"
    if i in (0, 3, 5):
        ms = 700 + i * 37
        tests.append(pj_entry(lat, "rerun", {
            "duration": 1.2, "outcome": "failed",
            "crash": {"path": "tests/test_suggest.py", "lineno": 9, "message": f"AssertionError: autocomplete took {ms}ms (> 500ms budget)"},
            "longrepr": f"tests/test_suggest.py:9: AssertionError: autocomplete took {ms}ms (> 500ms budget)"}, lineno=4))
    tests.append(pj_entry(lat, "passed", {"duration": 0.31, "outcome": "passed"}, lineno=4))
    tests.append(pj_entry("tests/test_suggest.py::test_handles_emoji", "xfailed",
                          {"duration": 0.01, "outcome": "skipped", "longrepr": "known tokenizer limitation"}, lineno=15))
    created = 1798275600 + (DAYS[i] - 26) * 86400 + 600  # 2026-12-26T09:10:00Z shifted per run
    data = {
        "created": created, "duration": 8.1, "exitcode": 1, "root": "/home/runner/work/larkspur-search",
        "environment": {"Python": "3.12.7", "runsense.run_id": RUNS[i], "runsense.commit": COMMITS[i],
                        "runsense.config": "py3.12-linux"},
        "summary": {"total": len(tests)},
        "tests": tests,
    }
    return json.dumps(data, indent=2) + "\n"


# --------------------------------------------------------------------------- playwright

def pw_result(retry: int, status: str, duration: int, start: str, message: str | None = None,
              attachments: list[str] | None = None) -> dict:
    r = {"workerIndex": retry, "status": status, "duration": duration, "retry": retry, "startTime": start + ".000Z",
         "attachments": [{"name": "screenshot" if a.endswith(".png") else "trace",
                          "contentType": "image/png" if a.endswith(".png") else "application/zip", "path": a}
                         for a in (attachments or [])]}
    if message:
        r["error"] = {"message": message, "stack": message.splitlines()[0] + "\n    at e2e/spec.ts:1:1"}
        r["errors"] = [{"message": message}]
    return r


def pw_test(project: str, status: str, results: list[dict], expected: str = "passed") -> dict:
    return {"timeout": 30000, "annotations": [], "expectedStatus": expected, "projectId": project,
            "projectName": project, "results": results, "status": status}


def e2e(i: int) -> str:
    start = ts(i, 20)
    tr = "test-results"
    pay_msg = ("\u001b[31mTimeoutError: locator.click: Timeout 10000ms exceeded.\u001b[39m\nCall log:\n"
               "  - waiting for getByRole('button', { name: 'Pay now' })")
    if i in (1, 3, 5):
        pay_chromium = pw_test("chromium", "flaky", [
            pw_result(0, "failed", 12044, start, pay_msg, [f"{tr}/checkout-guest-pay-chromium/test-failed-1.png",
                                                            f"{tr}/checkout-guest-pay-chromium/trace.zip"]),
            pw_result(1, "passed", 4120, start)])
    else:
        pay_chromium = pw_test("chromium", "expected", [pw_result(0, "passed", 4010, start)])
    pay_webkit = pw_test("webkit", "expected", [pw_result(0, "passed", 5210, start)])
    conf_msg = 'Error: expect(received).toHaveText(expected)\n\nExpected pattern: /Order #LK-\\d{6}/\nReceived string: "Order #undefined"'
    if i >= 4:
        conf = pw_test("chromium", "unexpected", [
            pw_result(r, "failed", 2300, start, conf_msg, [f"{tr}/checkout-confirmation-chromium-retry{r}/test-failed-1.png"])
            for r in range(3)])
    else:
        conf = pw_test("chromium", "expected", [pw_result(0, "passed", 2100, start)])
    gift = {"timeout": 30000, "annotations": [{"type": "skip", "description": "gift cards disabled in staging"}],
            "expectedStatus": "skipped", "projectId": "chromium", "projectName": "chromium",
            "results": [pw_result(0, "skipped", 0, start)], "status": "skipped"}
    if i == 5:
        mugs = pw_test("chromium", "unexpected", [pw_result(r, "timedOut", 15002, start, "Test timeout of 15000ms exceeded.")
                                                  for r in range(3)])
        avatar = pw_test("chromium", "unexpected", [pw_result(r, "failed", 10400, start,
                         "TimeoutError: locator.setInputFiles: Timeout 10000ms exceeded.\nCall log:\n  - waiting for getByTestId('avatar-upload')",
                         [f"{tr}/account-avatar-chromium-retry{r}/test-failed-1.png"]) for r in range(3)])
    else:
        mugs = pw_test("chromium", "expected", [pw_result(0, "passed", 3300, start)])
        avatar = pw_test("chromium", "expected", [pw_result(0, "passed", 2900, start)])

    def spec(title: str, file: str, line: int, tests: list[dict]) -> dict:
        return {"title": title, "ok": all(t["status"] in ("expected", "flaky", "skipped") for t in tests), "tags": [],
                "id": f"{file}-{line}", "file": file, "line": line, "column": 7, "tests": tests}

    data = {
        "config": {"rootDir": "/home/runner/work/larkspur-web/e2e",
                   "metadata": {"runsense.run_id": RUNS[i], "runsense.commit": COMMITS[i], "runsense.branch": "main"},
                   "projects": [{"name": "chromium", "retries": 2}, {"name": "webkit", "retries": 2}]},
        "suites": [
            {"title": "checkout.spec.ts", "file": "checkout.spec.ts", "line": 0, "column": 0, "specs": [], "suites": [
                {"title": "Checkout", "file": "checkout.spec.ts", "line": 4, "column": 6, "specs": [
                    spec("guest can pay with card", "checkout.spec.ts", 10, [pay_chromium, pay_webkit]),
                    spec("shows order confirmation number", "checkout.spec.ts", 31, [conf]),
                    spec("applies gift card", "checkout.spec.ts", 45, [gift]),
                ]}]},
            {"title": "search.spec.ts", "file": "search.spec.ts", "line": 0, "column": 0,
             "specs": [spec("finds mugs", "search.spec.ts", 5, [mugs])], "suites": []},
            {"title": "account.spec.ts", "file": "account.spec.ts", "line": 0, "column": 0, "specs": [], "suites": [
                {"title": "Profile", "file": "account.spec.ts", "line": 3, "column": 6,
                 "specs": [spec("updates profile avatar", "account.spec.ts", 12, [avatar])]}]},
        ],
        "errors": [],
        "stats": {"startTime": start + ".000Z", "duration": 61000.0},
    }
    return json.dumps(data, indent=2) + "\n"


# --------------------------------------------------------------------------- eggplant

def egg_log(script: str, i: int, minute: int, events: list[tuple[str, str]], duration: str) -> str:
    base = f"2026-12-{DAYS[i]:02d} 09:{minute:02d}"
    lines = [f"{base}:00.050 +0000\tSTART\t\tRunning {script}.script (suite LarkspurKiosk)",
             f"{base}:01.000 +0000\tConnect\t\tSUT kiosk-win11-0{i + 1} via VNC"]
    for n, (event, details) in enumerate(events, start=2):
        lines.append(f"{base}:{n * 5:02d}.400 +0000\t{event}\t\t{details}")
    lines.append(f"{base}:59.000 +0000\tEND\t\tDuration {duration}")
    return "\n".join(lines) + "\n"


def eggplant() -> dict[str, str]:
    files: dict[str, str] = {}
    scripts = {
        "Login": (30, lambda i: ("Failure", [("Click", "LoginButton at (412, 388)"),
                                             ("Error", f"Image Not Found: WelcomeBanner (searched for {10 + i}.0 seconds)"),
                                             ("Failure", "Login.script failed with 1 error")]) if i in (2, 4) else
                  ("Success", [("Click", "LoginButton at (412, 388)"), ("Success", "Login.script executed successfully")])),
        "PlaceOrder": (35, lambda i: ("Error", [("Exception", f"Connection to SUT failed: kiosk-win11-0{i + 1}:5900 (Connection refused)"),
                                                ("Error", "PlaceOrder.script aborted by exception")]) if i == 2 else
                       ("Success", [("TypeText", '"MUG-001"'), ("Success", "PlaceOrder.script executed successfully")])),
        "PrintReceipt": (40, lambda i: ("Failure", [("Error", "Image Not Found: ReceiptPrintedToast (searched for 8.0 seconds)"),
                                                    ("Failure", "PrintReceipt.script failed with 1 error")]) if i == 5 else
                         ("Success", [("Success", "PrintReceipt.script executed successfully")])),
    }
    for script, (minute, outcome) in scripts.items():
        rows = ["RunDate,Status,Duration,Errors,Warnings,Exceptions,LogFile,RunID"]
        for i in range(len(RUNS)):
            status, events = outcome(i)
            dur = "00:00:59"
            folder = f"202612{DAYS[i]:02d}_09{minute:02d}00"
            errors = sum(1 for e, _ in events if e == "Error")
            exc = sum(1 for e, _ in events if e == "Exception")
            rows.append(f"2026-12-{DAYS[i]:02d} 09:{minute:02d}:00 +0000,{status},{dur},{errors},0,{exc},"
                        f"{folder}/LogFile.txt,{RUNS[i]}")
            files[f"eggplant/LarkspurKiosk.suite/Results/{script}/{folder}/LogFile.txt"] = egg_log(script, i, minute, events, dur)
        files[f"eggplant/LarkspurKiosk.suite/Results/{script}/RunHistory.csv"] = "\r\n".join(rows) + "\r\n"
    return files


def main() -> None:
    if ROOT.exists():
        shutil.rmtree(ROOT)
    files: dict[str, str] = {}
    for i, rid in enumerate(RUNS):
        for rel, text in backend(i).items():
            files[f"{rid}/{rel}"] = text
        files[f"{rid}/api/pytest-junit.xml"] = api(i)
        files[f"{rid}/search/pytest-report.json"] = search(i)
        files[f"{rid}/e2e/playwright-report.json"] = e2e(i)
    files.update(eggplant())
    for rel, text in files.items():
        path = ROOT / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="")
    print(f"wrote {len(files)} files under {ROOT}")


if __name__ == "__main__":
    main()
