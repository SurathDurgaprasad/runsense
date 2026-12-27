"""Generate synthetic nightly results for "BazaarLane", a fictional online store.

Seven nightly runs in four formats (Playwright JSON, pytest-json-report, JUnit XML,
Eggplant LogFile.txt) with planted problems the analyser should find:
  - flaky UI login (passes on retry), flaky search suggestions, flaky inventory sync deadlock,
    flaky kiosk barcode image match
  - a staging API outage on 16 Dec (environment incident)
  - a coupon panel redesign that breaks 3 checkout tests on 20 Dec (new cluster)
  - a GST rounding regression from 19 Dec, a null shipment bug from 18 Dec
  - a missing refund token and a stale receipt image that fail every night
Run:  python samples/generate_samples.py samples/runs
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from xml.sax.saxutils import escape as _escape


def escape(s):
    return _escape(s, {'"': '&quot;'})

DATES = ["12-14", "12-15", "12-16", "12-17", "12-18", "12-19", "12-20"]
OUTAGE, LAST = 2, 6


def pw_error(msg, line):
    return {"message": msg, "stack": f"{msg.splitlines()[0]}\n    at /ci/bazaarlane-e2e/tests/{line}"}


def playwright(i: int, rnd: random.Random) -> dict:
    specs = {
        "auth.spec.ts": ["user can log in", "shows error on bad password", "logout clears session", "remember me keeps session"],
        "search.spec.ts": ["search suggestions appear", "search filters by category", "empty search shows tips"],
        "cart.spec.ts": ["add item to cart", "update quantity", "remove item"],
        "checkout.spec.ts": ["apply coupon SAVE10", "apply expired coupon shows error", "coupon removed when cart emptied",
                             "pay with UPI", "pay with card", "order confirmation email shown"],
    }
    suites = []
    for file, titles in specs.items():
        out_specs = []
        for line, title in enumerate(titles, 1):
            for project in ("chromium", "webkit"):
                results = [{"status": "passed", "duration": rnd.randint(900, 4200), "retry": 0}]
                if title == "user can log in" and project == "chromium" and i in (1, 3, 5):
                    results = [{"status": "failed", "duration": 5010, "retry": 0, "error": pw_error(
                        "Error: expect(locator).toBeVisible() failed\n\nLocator: getByRole('button', { name: 'Sign in' })\nExpected: visible\nTimeout: 5000ms", f"auth.spec.ts:{line * 8}:31")},
                               {"status": "passed", "duration": 2300, "retry": 1}]
                if title == "search suggestions appear" and project == "webkit" and i in (1, 4, 6):
                    results = [{"status": "timedOut", "duration": 30000, "retry": 0, "error": pw_error(
                        f"Error: page.waitForResponse: Timeout {rnd.choice([30000, 30000, 15000])}ms exceeded while waiting for event \"response\" /api/suggest", f"search.spec.ts:{line * 9}:18")}]
                if file == "checkout.spec.ts" and "coupon" in title and i == LAST:
                    results = [{"status": "failed", "duration": 7020, "retry": 0, "error": pw_error(
                        "Error: locator.click: Timeout 7000ms exceeded.\nCall log:\n  - waiting for getByTestId('coupon-apply')\n\nLocator: getByTestId('coupon-apply')", f"checkout.spec.ts:{line * 11}:24")}]
                status = "expected" if results[-1]["status"] == "passed" and len(results) == 1 else (
                    "flaky" if results[-1]["status"] == "passed" else "unexpected")
                out_specs.append({"title": title, "file": file, "line": line * 8,
                                  "tests": [{"projectName": project, "status": status, "results": results}]})
        suites.append({"title": file, "file": file, "specs": out_specs, "suites": []})
    return {"config": {"version": "1.49.1"}, "stats": {"startTime": f"2026-{DATES[i]}T20:30:00.000Z"}, "suites": suites}


def pytest_report(i: int, rnd: random.Random) -> dict:
    names = ["test_list_products", "test_product_detail", "test_create_order", "test_order_total_with_gst",
             "test_cancel_order", "test_inventory_sync", "test_stock_reservation", "test_price_history",
             "test_wishlist_add", "test_wishlist_remove", "test_address_validation", "test_pincode_lookup",
             "test_delivery_slots", "test_refund_status", "test_invoice_pdf", "test_loyalty_points",
             "test_rate_limit_headers", "test_health"]
    tests = []
    for n in names:
        module = "orders" if "order" in n or "refund" in n or "invoice" in n else "catalog"
        nodeid = f"tests/api/test_{module}.py::{n}"
        t = {"nodeid": nodeid, "outcome": "passed", "call": {"duration": round(rnd.uniform(0.05, 0.9), 3)}}
        crash, longrepr = None, ""
        if i == OUTAGE:
            port = 8443
            crash = {"path": "tests/api/conftest.py", "lineno": 41,
                     "message": f"requests.exceptions.ConnectionError: HTTPSConnectionPool(host='staging-api.bazaarlane.test', port={port}): Max retries exceeded (Caused by NewConnectionError: [Errno 111] Connection refused)"}
        elif n == "test_order_total_with_gst" and i >= 5:
            crash = {"path": f"tests/api/test_{module}.py", "lineno": 88, "message": "AssertionError: assert 1499.0 == 1529.0"}
            longrepr = ("    def test_order_total_with_gst(api, cart_with_two_items):\n        order = api.create_order(cart_with_two_items)\n"
                        ">       assert order['total'] == 1529.0\nE       AssertionError: assert 1499.0 == 1529.0\n\n"
                        f"tests/api/test_{module}.py:88: AssertionError")
        elif n == "test_inventory_sync" and i in (0, 3, 6):
            crash = {"path": "tests/api/test_catalog.py", "lineno": 133,
                     "message": "psycopg2.errors.DeadlockDetected: deadlock detected\nDETAIL:  Process 4121 waits for ShareLock on transaction 99812"}
        if crash:
            longrepr = longrepr or f"{crash['path']}:{crash['lineno']}: {crash['message'].splitlines()[0]}"
            t = {"nodeid": nodeid, "outcome": "failed", "call": {"duration": 0.02, "crash": crash, "longrepr": longrepr}}
        tests.append(t)
    return {"created": 1765700000 + i * 86400, "tests": tests}


def junit(i: int, rnd: random.Random) -> str:
    cases = []
    tests = {"com.bazaarlane.orders.OrderServiceTest": ["placeOrder", "cancelBeforeDispatch", "cancelAfterDispatch", "splitShipment", "reorder"],
             "com.bazaarlane.payments.PaymentGatewayTest": ["chargeUpi", "chargeCard", "refundFull", "refundPartial", "webhookSignature"],
             "com.bazaarlane.pricing.PriceEngineTest": ["applyCoupon", "stackingRules", "festivalSale", "roundingRupee"]}
    fails = 0
    for cls, names in tests.items():
        for n in names:
            body = ""
            if cls.endswith("PaymentGatewayTest") and n == "refundPartial":
                fails += 1
                msg = "Missing environment variable BAZAARLANE_REFUND_TOKEN"
                body = (f'<error message="{escape(msg)}" type="java.lang.IllegalStateException">java.lang.IllegalStateException: {escape(msg)}\n'
                        "\tat com.bazaarlane.payments.RefundClient.&lt;init&gt;(RefundClient.java:27)\n"
                        "\tat com.bazaarlane.payments.PaymentGatewayTest.refundPartial(PaymentGatewayTest.java:112)</error>")
            elif n == "cancelAfterDispatch" and i >= 4:
                fails += 1
                msg = 'Cannot invoke "com.bazaarlane.orders.Shipment.getStatus()" because "shipment" is null'
                body = (f'<failure message="java.lang.NullPointerException: {escape(msg)}" type="java.lang.NullPointerException">'
                        f"java.lang.NullPointerException: {escape(msg)}\n"
                        "\tat com.bazaarlane.orders.OrderService.cancel(OrderService.java:214)\n"
                        "\tat com.bazaarlane.orders.OrderServiceTest.cancelAfterDispatch(OrderServiceTest.java:77)</failure>")
            cases.append(f'  <testcase classname="{cls}" name="{n}" time="{rnd.uniform(0.01, 0.6):.3f}">{body}</testcase>')
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<testsuite name="bazaarlane-services" tests="{len(cases)}" '
            f'failures="{fails}" timestamp="2026-{DATES[i]}T20:10:00">\n' + "\n".join(cases) + "\n</testsuite>\n")


def eggplant(i: int, rnd: random.Random) -> str:
    rows = ["Time\tMessage\tText"]
    base = f"2026-{DATES[i]} 02:{{m:02d}}:{{s:02d}}.000 +0530"
    t = 0
    for script in ("Kiosk_Login", "Kiosk_ScanBarcode", "Kiosk_PrintReceipt", "Kiosk_Logout"):
        def ts():
            nonlocal t
            t += rnd.randint(2, 9)
            return base.format(m=t // 60 % 60, s=t % 60)
        rows.append(f"{ts()}\tSTART\tRunning {script}.script")
        rows.append(f"{ts()}\tClick\t{script.split('_')[1]}Button at ({rnd.randint(100, 900)}, {rnd.randint(100, 600)})")
        dur = rnd.uniform(8, 25)
        if script == "Kiosk_PrintReceipt":
            rows.append(f"{ts()}\tFAILURE\tImage Not Found: ReceiptHeader (searched for 20.0 seconds)")
            rows.append(f"{ts()}\tEND\tFailed after {dur + 20:.1f} seconds")
        elif script == "Kiosk_ScanBarcode" and i in (1, 4):
            rows.append(f"{ts()}\tFAILURE\tImage Not Found: BarcodeAccepted (searched for 10.0 seconds)")
            rows.append(f"{ts()}\tEND\tFailed after {dur + 10:.1f} seconds")
        else:
            rows.append(f"{ts()}\tEND\tSucceeded after {dur:.1f} seconds")
    return "\n".join(rows) + "\n"


def main(out: str):
    root = Path(out)
    for i, date in enumerate(DATES):
        rnd = random.Random(1000 + i)
        run = root / f"nightly-{date}"
        (run / "ui").mkdir(parents=True, exist_ok=True)
        (run / "api").mkdir(exist_ok=True)
        (run / "services").mkdir(exist_ok=True)
        (run / "kiosk").mkdir(exist_ok=True)
        (run / "ui" / "playwright-report.json").write_text(json.dumps(playwright(i, rnd), indent=1))
        (run / "api" / "pytest-report.json").write_text(json.dumps(pytest_report(i, rnd), indent=1))
        (run / "services" / "TEST-bazaarlane-services.xml").write_text(junit(i, rnd))
        (run / "kiosk" / "LogFile.txt").write_text(eggplant(i, rnd))
    print(f"Wrote {len(DATES)} runs to {root}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "samples/runs")
