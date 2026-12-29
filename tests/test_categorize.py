import pytest

from runsense.categorize import Category, categorize, next_steps, suspected_owner
from runsense.model import Status, TestResult


def _r(message="", stack=None, status=Status.FAILED, phase=None, name="t", file=None):
    return TestResult(suite="s", test_id="s::" + name, name=name, status=status,
                      message=message, stack_trace=stack, phase=phase, file=file)


@pytest.mark.parametrize("message,expected", [
    ("AssertionError: assert 3 == 4", Category.ASSERTION),
    ("expect(received).toBe(expected) Expected: 200 Received: 500", Category.ASSERTION),
    ("expected:<42> but was:<41>", Category.ASSERTION),
    ("Test timeout of 30000ms exceeded.", Category.TIMEOUT),
    ("java.net.SocketTimeoutException: Read timed out", Category.TIMEOUT),
    ("locator.click: Timeout 10000ms exceeded. waiting for getByRole('button', { name: 'Pay' })", Category.LOCATOR),
    ("org.openqa.selenium.NoSuchElementException: Unable to locate element: #checkout", Category.LOCATOR),
    ("Image not found: CheckoutButton", Category.LOCATOR),
    ("requests.exceptions.ConnectionError: Max retries exceeded (Connection refused)", Category.NETWORK),
    ("page.goto: net::ERR_CONNECTION_RESET at https://staging.example.test", Category.NETWORK),
    ("Error: getaddrinfo ENOTFOUND db.internal", Category.NETWORK),
    ("503 Service Unavailable", Category.NETWORK),
    ("java.lang.OutOfMemoryError: Java heap space", Category.INFRA),
    ("Target page, context or browser has been closed", Category.INFRA),
    ("OSError: [Errno 28] No space left on device", Category.INFRA),
    ("KeyError: 'PAYMENTS_API_URL' environment variable not set", Category.ENVIRONMENT),
    ("ModuleNotFoundError: No module named 'psycopg'", Category.ENVIRONMENT),
    ("Something odd happened", Category.UNKNOWN),
])
def test_categorises_common_failures(message, expected):
    assert categorize(_r(message)) == expected


def test_setup_phase_errors_are_setup_teardown():
    r = _r("failed on setup with \"fixture 'db' raised ValueError\"", status=Status.ERROR, phase="setup")
    assert categorize(r) == Category.SETUP_TEARDOWN


def test_hook_failures_are_setup_teardown():
    assert categorize(_r('"beforeAll" hook timeout of 30000ms exceeded.')) == Category.SETUP_TEARDOWN


def test_message_empty_uses_stack_trace():
    assert categorize(_r("", stack="java.lang.AssertionError: expected true")) == Category.ASSERTION


def test_suspected_owner_heuristics():
    assert suspected_owner(Category.ASSERTION, _r("assert 1 == 2")) == "product"
    assert suspected_owner(Category.LOCATOR, _r("not found")) == "test"
    assert suspected_owner(Category.NETWORK, _r("refused")) == "infra"
    assert suspected_owner(Category.ASSERTION, _r("x"), is_flaky=True) == "test"


def test_runtime_error_in_product_code_points_to_product():
    r = _r("TypeError: Cannot read properties of undefined (reading 'total')",
           stack="at computeTotal (src/cart/total.ts:12:5)\nat tests/cart.spec.ts:30:7")
    assert categorize(r) == Category.UNKNOWN
    assert suspected_owner(Category.UNKNOWN, r) == "product"


def test_every_category_has_next_steps():
    for c in Category:
        steps = next_steps(c)
        assert steps and all(isinstance(s, str) for s in steps)
