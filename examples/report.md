## ❌ runsense: Gate FAILED

gate FAILED: 7 new failure(s) (max allowed 0), 5 known.

**27 tests** in 6 run(s) (0 from history): 10 passed, 12 failed, 0 errors, 2 flaky, 3 skipped. Pass rate 50.0%.
Latest commit `e9a0c57`.

### New failures (7)

| Test | Category | Message | Flaky |
|---|---|---|---|
| `PrintReceipt`<br><sub>LarkspurKiosk</sub> | Element not found | Image Not Found: ReceiptPrintedToast (searched for 8.0 seconds) |  |
| `updates profile avatar`<br><sub>account.spec.ts > Profile</sub> | Element not found | TimeoutError: locator.setInputFiles: Timeout 10000ms exceeded. Call log: - waiting for getByTestId('avatar-upload') |  |
| `finds mugs`<br><sub>search.spec.ts</sub> | Timeout | Test timeout of 15000ms exceeded. |  |
| `test_order_total_includes_shipping`<br><sub>tests.api.test_orders.TestOrders</sub> | Assertion | AssertionError: assert 1049 == 1099 |  |
| `test_search_by_sku[MUG-001]`<br><sub>tests.api.test_search</sub> | Network | requests.exceptions.ConnectionError: HTTPConnectionPool(host='opensearch-2', port=9200): Max retries exceeded with url:… |  |
| `test_reindex_catalog`<br><sub>tests/test_indexer.py::TestIndexer</sub> | Network | requests.exceptions.ConnectionError: HTTPConnectionPool(host='opensearch-1', port=9200): Max retries exceeded with url:… | yes |
| `test_exact_match_ranks_first`<br><sub>tests/test_ranking.py</sub> | Network | requests.exceptions.ConnectionError: HTTPConnectionPool(host='opensearch-0', port=9200): Max retries exceeded with url:… |  |

### Failure clusters (10)

| Impact | Category | Tests | Runs | Likely owner | Signature |
|---|---|---|---|---|---|
| 17 🆕 | Network | 3 | 1 | infra | `requests.exceptions.connectionerror: httpconnectionpool(host='opensearch-<n>', port=<n>):…` |
| 11 🆕 | Assertion | 1 | 2 | product | `assertionerror: assert <n> == <n>` |
| 10 | Assertion | 1 | 6 | product | `assertionerror: assert 'tee-<n>' == 'mug-<n>'` |
| 10 | Timeout | 1 | 6 | test | `condition with alias 'cart <n> expired' didn't complete within <n> milliseconds` |
| 10 🆕 | Element not found | 1 | 1 | test | `image not found: receiptprintedtoast (searched for <n> seconds)` |
| 10 🆕 | Timeout | 1 | 1 | test | `test timeout of <n>ms exceeded.` |
| 10 🆕 | Element not found | 1 | 1 | test | `timeouterror: locator.setinputfiles: timeout <n>ms exceeded.` |
| 7 | Assertion | 1 | 3 | test | `expected:<refunded> but was:<pending>` |
| 6 | Assertion | 1 | 2 | product | `error: expect(received).tohavetext(expected)` |
| 6 | Assertion | 1 | 2 | product | `expected:<<n>> but was:<<n>>` |

<details><summary>Suggested next steps per cluster</summary>

**Network**: `requests.exceptions.connectionerror: httpconnectionpool(host='opensearch-<n>', port=<n>):…`
- `tests.api.test_search::test_search_by_sku[MUG-001]`
- `tests/test_ranking.py::test_exact_match_ranks_first`
- `tests/test_indexer.py::TestIndexer::test_reindex_catalog`
- Next: Check health of the dependent service or SUT host at the failure timestamp.

**Assertion**: `assertionerror: assert <n> == <n>`
- `tests.api.test_orders.TestOrders::test_order_total_includes_shipping`
- Next: Compare expected vs actual values; check whether a recent product change altered behaviour.

**Assertion**: `assertionerror: assert 'tee-<n>' == 'mug-<n>'`
- `tests/test_ranking.py::test_typo_tolerance[mugg]`
- Next: Compare expected vs actual values; check whether a recent product change altered behaviour.

**Timeout**: `condition with alias 'cart <n> expired' didn't complete within <n> milliseconds`
- `com.larkspur.cart.CartServiceTest::expiresStaleCarts`
- Next: Check whether the operation got slower (recent commits, slower test data, cold caches).

**Element not found**: `image not found: receiptprintedtoast (searched for <n> seconds)`
- `LarkspurKiosk/PrintReceipt`
- Next: Verify the selector/image still matches the current UI (renamed ids, text, layout changes).

**Timeout**: `test timeout of <n>ms exceeded.`
- `search.spec.ts::finds mugs [chromium]`
- Next: Check whether the operation got slower (recent commits, slower test data, cold caches).

**Element not found**: `timeouterror: locator.setinputfiles: timeout <n>ms exceeded.`
- `account.spec.ts::Profile > updates profile avatar [chromium]`
- Next: Verify the selector/image still matches the current UI (renamed ids, text, layout changes).

**Assertion**: `expected:<refunded> but was:<pending>`
- `com.larkspur.payments.PaymentGatewayTest::refundsPartialAmount`
- Next: Compare expected vs actual values; check whether a recent product change altered behaviour.

**Assertion**: `error: expect(received).tohavetext(expected)`
- `checkout.spec.ts::Checkout > shows order confirmation number [chromium]`
- Next: Compare expected vs actual values; check whether a recent product change altered behaviour.

**Assertion**: `expected:<<n>> but was:<<n>>`
- `com.larkspur.cart.CartServiceTest::appliesPercentageDiscount`
- Next: Compare expected vs actual values; check whether a recent product change altered behaviour.

</details>

### Flaky tests (7)

| Score | Test | History (old to new) | Why |
|---|---|---|---|
| 1.00 | `refundsPartialAmount`<br><sub>com.larkspur.payments.PaymentGatewayTest</sub> | `PFPFPF` | passed and failed on the same commit/config (1x); 5 pass/fail flips over 6 runs (rate 1.00) |
| 1.00 | `test_list_orders_paginates`<br><sub>tests.api.test_orders.TestOrders</sub> | `PFPPPP` | passed and failed on the same commit/config (1x) |
| 0.80 | `Login`<br><sub>LarkspurKiosk</sub> | `PPFPFP` | 4 pass/fail flips over 6 runs (rate 0.80) |
| 0.60 | `test_reindex_catalog`<br><sub>tests/test_indexer.py::TestIndexer</sub> | `PPFPPF` | 3 pass/fail flips over 6 runs (rate 0.60) |
| 0.50 | `guest can pay with card`<br><sub>checkout.spec.ts > Checkout</sub> | `PKPKPK` | passed after retry in 3 of 6 runs |
| 0.50 | `test_autocomplete_latency`<br><sub>tests/test_suggest.py</sub> | `KPPKPK` | passed after retry in 3 of 6 runs |
| 0.33 | `recalculatesTaxOnAddressChange`<br><sub>com.larkspur.cart.CartServiceTest</sub> | `PKPPKP` | passed after retry in 2 of 6 runs |

History: P pass, F fail, K passed on retry, S skipped.

<details><summary>Quarantine candidates</summary>

- `com.larkspur.payments.PaymentGatewayTest::refundsPartialAmount` (score 1.00)
- `tests.api.test_orders.TestOrders::test_list_orders_paginates` (score 1.00)
- `LarkspurKiosk/Login` (score 0.80)
- `tests/test_indexer.py::TestIndexer::test_reindex_catalog` (score 0.60)
- `checkout.spec.ts::Checkout > guest can pay with card [chromium]` (score 0.50)
- `tests/test_suggest.py::test_autocomplete_latency` (score 0.50)
- `com.larkspur.cart.CartServiceTest::recalculatesTaxOnAddressChange` (score 0.33)

</details>

<sub>Generated by runsense. Categories and owners are heuristics.</sub>
