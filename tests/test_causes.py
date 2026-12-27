import pytest
from runsense.causes import classify


@pytest.mark.parametrize("msg,category", [
    ("TimeoutError: Timed out after 30000ms waiting for selector '#coupon-apply'", "timeout"),
    ("Error: expect(locator).toBeVisible() failed\n\nLocator: getByRole('button')", "locator"),
    ("NoSuchElementException: Unable to locate element: {\"method\":\"css selector\"}", "locator"),
    ("Image Not Found: SignInBanner (searched for 30.0 seconds)", "image-match"),
    ("AssertionError: assert 1499.0 == 1529.0", "assertion"),
    ("ConnectionRefusedError: [Errno 111] Connection refused", "network"),
    ("Error: page.goto: net::ERR_CONNECTION_REFUSED at https://x.test", "network"),
    ("requests.exceptions.HTTPError: 503 Server Error: Service Unavailable", "server-error"),
    ("AssertionError: expected status 401 but got 401 Unauthorized", "auth"),
    ("TypeError: Cannot read properties of undefined (reading 'price')", "code-defect"),
    ("KeyError: 'BAZAARLANE_API_TOKEN'", "environment"),
    ("ModuleNotFoundError: No module named 'faker'", "environment"),
    ("psycopg2.OperationalError: deadlock detected", "data-state"),
    ("Something odd happened", "unknown"),
])
def test_classifies_common_failures(msg, category):
    assert classify(msg).category == category


def test_every_category_has_cause_and_fix():
    c = classify("TimeoutError: waited")
    assert c.likely_cause and c.suggested_fix and 0 < c.confidence <= 1


@pytest.mark.parametrize("msg,subject", [
    ("Error: locator.click: Timeout 7000ms exceeded.\n\nLocator: getByTestId('coupon-apply')", "getByTestId('coupon-apply')"),
    ("TimeoutError: Timed out after 30000ms waiting for selector '#coupon-apply'", "'#coupon-apply'"),
    ("Image Not Found: ReceiptHeader (searched for 20.0 seconds)", "ReceiptHeader"),
    ("Missing environment variable BAZAARLANE_REFUND_TOKEN", "BAZAARLANE_REFUND_TOKEN"),
    ("ConnectionError: HTTPSConnectionPool(host='staging-api.bazaarlane.test', port=8443)", "staging-api.bazaarlane.test"),
    ("AssertionError: assert 1499.0 == 1529.0", "1499.0 == 1529.0"),
    ('java.lang.NullPointerException: Cannot invoke "Shipment.getStatus()" because "shipment" is null', "shipment is null"),
    ("TypeError: Cannot read properties of undefined (reading 'price')", "reading 'price'"),
    ("Something odd", ""),
])
def test_subject_pulls_the_identifying_detail(msg, subject):
    from runsense.causes import subject_of
    assert subject_of(msg) == subject
