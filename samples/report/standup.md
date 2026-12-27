# BazaarLane nightly: 82.4% pass rate in nightly-12-20 (12 failing)

8 tests newly failing in nightly-12-20, from 3 causes.

Across 7 runs and 68 tests: 9 distinct failure causes, 4 flaky tests, 8 new failures, 2 still failing.

## Environment incidents

- nightly-12-16: 18 tests failed with network / environment unreachable (`requests.exceptions.ConnectionError: HTTPSConnectionPool(host='staging-api.bazaa`). Not counted as flaky.

## New failures

- `checkout.spec.ts > apply coupon SAVE10 [chromium]`: Error: locator.click: Timeout 7000ms exceeded. (Locator: getByTestId('coupon-apply'))
- `checkout.spec.ts > apply coupon SAVE10 [webkit]`: Error: locator.click: Timeout 7000ms exceeded. (Locator: getByTestId('coupon-apply'))
- `checkout.spec.ts > apply expired coupon shows error [chromium]`: Error: locator.click: Timeout 7000ms exceeded. (Locator: getByTestId('coupon-apply'))
- `checkout.spec.ts > apply expired coupon shows error [webkit]`: Error: locator.click: Timeout 7000ms exceeded. (Locator: getByTestId('coupon-apply'))
- `checkout.spec.ts > coupon removed when cart emptied [chromium]`: Error: locator.click: Timeout 7000ms exceeded. (Locator: getByTestId('coupon-apply'))
- `checkout.spec.ts > coupon removed when cart emptied [webkit]`: Error: locator.click: Timeout 7000ms exceeded. (Locator: getByTestId('coupon-apply'))
- `com.bazaarlane.orders.OrderServiceTest::cancelAfterDispatch`: java.lang.NullPointerException: Cannot invoke "com.bazaarlane.orders.Shipment.getStatus()" because "shipment" is null
- `tests/api/test_orders.py::test_order_total_with_gst`: AssertionError: assert 1499.0 == 1529.0

## Top causes

- **Element / locator problem: getByTestId('coupon-apply')** NEW, 6 tests: Prefer role/test-id locators over CSS, wait for the element's state rather than sleeping, and check the last UI commit for renamed attributes.
- **Code defect / contract change: shipment is null**, 1 test: Look at the top stack frame: if it's in product code, raise a bug; if it's in a test helper, update it for the new response shape and add a schema check.
- **Assertion / wrong value: 1499.0 == 1529.0**, 1 test: Compare expected vs actual: if the new value is correct, update the test and its data; if not, raise a bug with the run link and the two values.
- **Image not found (image-based automation): ReceiptHeader**, 1 test: Recapture the image at the SUT's resolution, lower the tolerance only slightly, add a WaitFor on a stable anchor first, or switch that step to OCR/text search.
- **Environment / configuration: BAZAARLANE_REFUND_TOKEN**, 1 test: Pin the dependency in requirements or the image, check the CI secret or env var is defined for this job, and fail fast with a clear message in a session fixture.

## Flaky

History, oldest first: P pass, F fail, R passed on retry, ! outage, - skipped.

- `auth.spec.ts > user can log in [chromium]` history `PRPRPRP` (score 0.6)
- `search.spec.ts > search suggestions appear [webkit]` history `PFPPFPF` (score 0.58)
- `tests/api/test_catalog.py::test_inventory_sync` history `FP!FPPF` (score 0.56)
- `Kiosk_ScanBarcode` history `PFPPFPP` (score 0.47)

## Still failing

- `Kiosk_PrintReceipt` history `FFFFFFF`: Image Not Found: ReceiptHeader (searched for 20.0 seconds)
- `com.bazaarlane.payments.PaymentGatewayTest::refundPartial` history `FFFFFFF`: Missing environment variable BAZAARLANE_REFUND_TOKEN
