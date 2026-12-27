"""Heuristic failure categorisation, owner guess and next-step suggestions.

Rules are ordered: the first matching rule wins. Locator and setup/teardown
rules come before the generic timeout rule because Playwright reports a
missing element as "Timeout ... exceeded ... waiting for locator".
"""

from __future__ import annotations

import re
from enum import Enum

from .model import TestResult


class Category(str, Enum):
    SETUP_TEARDOWN = "setup_teardown"
    LOCATOR = "element_not_found"
    INFRA = "infra_oom"
    NETWORK = "network"
    ENVIRONMENT = "environment_config"
    TIMEOUT = "timeout"
    ASSERTION = "assertion"
    UNKNOWN = "unknown"


_RULES: list[tuple[Category, re.Pattern[str]]] = [
    (Category.SETUP_TEARDOWN, re.compile(
        r"failed on (setup|teardown)|error at (setup|teardown)|\b(before|after)(all|each)\b[\"']? hook"
        r"|@(Before|After)(All|Each|Class)?\b|fixture '[\w-]+' (raised|not found)|in (setup|teardown) of"
        r"|tearDown|setUpClass|OneTimeSetUp", re.I)),
    (Category.LOCATOR, re.compile(
        r"waiting for (locator|getBy|selector)|locator resolved to \d+ elements|NoSuchElement"
        r"|Unable to locate element|element (is )?not (found|visible|attached|clickable)"
        r"|StaleElementReference|ElementNotInteractable|ElementClickIntercepted|strict mode violation"
        r"|image not found|no image found|Could not find (image|element|text)", re.I)),
    (Category.INFRA, re.compile(
        r"OutOfMemory|MemoryError|heap space|exit code 137|\bOOM\b|Killed|No space left on device"
        r"|browser has been closed|Target crashed|page crashed|worker process exited unexpectedly"
        r"|Segmentation fault|SIGKILL|agent (lost|disconnected)|runner .* lost", re.I)),
    (Category.NETWORK, re.compile(
        r"Connection ?(refused|reset|aborted|closed)|ConnectionError|(?-i:\bE(CONNREFUSED|CONNRESET|NOTFOUND|AI_AGAIN)\b)"
        r"|getaddrinfo|net::ERR_|socket hang up|\b50[234]\b.*(gateway|unavailable|timeout)?|Bad Gateway"
        r"|Service Unavailable|UnknownHostException|SSLError|certificate verify failed|Connection to SUT"
        r"|Unable to connect|Name or service not known", re.I)),
    (Category.ENVIRONMENT, re.compile(
        r"environment variable|env var|ModuleNotFoundError|ImportError|ClassNotFoundException"
        r"|NoClassDefFoundError|Cannot find module|missing (required )?(config|configuration|setting)"
        r"|Invalid configuration|permission denied|license|unsupported (version|platform)"
        r"|executable doesn't exist|browserType\.launch", re.I)),
    (Category.TIMEOUT, re.compile(
        r"time(d)? ?out|timeout|deadline exceeded|took longer than", re.I)),
    (Category.ASSERTION, re.compile(
        r"AssertionError|AssertionFailedError|ComparisonFailure|assert(ion)? failed|\bassert\b"
        r"|expect\(|to(Be|Equal|Have|Contain|Match)\w*|expected[:\s<].*but (was|got)|Expected:.*Received:"
        r"|Verification failed|AssertEqual", re.I | re.S)),
]

_PRODUCT_RUNTIME = re.compile(
    r"TypeError|NullPointerException|AttributeError|ReferenceError|IndexOutOfBounds|KeyError|ValueError"
    r"|ZeroDivisionError|IllegalStateException|IllegalArgumentException", re.I)
_TEST_PATH = re.compile(r"(^|[\\/])(tests?|specs?|e2e|__tests__)[\\/]|[._-](test|spec)\.\w+|test_\w+\.py", re.I)
_FRAME_PATH = re.compile(r"([\w./\\-]+\.(?:py|ts|js|tsx|jsx|java|kt|cs|rb|go|script))")


def _text(result: TestResult) -> str:
    return "\n".join(p for p in (result.message, result.stack_trace) if p)


def categorize(result: TestResult) -> Category:
    if result.phase in ("setup", "teardown"):
        return Category.SETUP_TEARDOWN
    text = _text(result)
    for category, pattern in _RULES:
        if pattern.search(text):
            return category
    return Category.UNKNOWN


def suspected_owner(category: Category, result: TestResult, is_flaky: bool = False) -> str:
    """Guess who should look first: "product", "test" or "infra"."""
    if is_flaky:
        return "test"
    if category in (Category.NETWORK, Category.INFRA, Category.ENVIRONMENT):
        return "infra"
    if category in (Category.LOCATOR, Category.SETUP_TEARDOWN):
        return "test"
    if category == Category.TIMEOUT:
        return "test"
    if category == Category.ASSERTION:
        return "product"
    text = _text(result)
    if _PRODUCT_RUNTIME.search(text):
        frames = _FRAME_PATH.findall(result.stack_trace or "")
        first = next((f for f in frames), None)
        if first is None or not _TEST_PATH.search(first):
            return "product"
        return "test"
    return "unknown"


NEXT_STEPS: dict[Category, list[str]] = {
    Category.ASSERTION: [
        "Compare expected vs actual values; check whether a recent product change altered behaviour.",
        "If the change is intended, update the expectation; otherwise file a product bug with the diff.",
        "Look at the cluster: many tests with the same assertion usually means one shared root cause.",
    ],
    Category.TIMEOUT: [
        "Check whether the operation got slower (recent commits, slower test data, cold caches).",
        "Replace fixed sleeps with explicit waits on a condition; avoid raising timeouts blindly.",
        "Compare the duration trend for this test across runs to separate slowness from hangs.",
    ],
    Category.LOCATOR: [
        "Verify the selector/image still matches the current UI (renamed ids, text, layout changes).",
        "Prefer role/test-id locators (or refreshed reference images for Eggplant) over brittle CSS/XPath.",
        "Check whether the element appears late: wait for the app state instead of the element alone.",
    ],
    Category.NETWORK: [
        "Check health of the dependent service or SUT host at the failure timestamp.",
        "Confirm DNS, proxy and firewall settings on the CI agent; retry once to rule out a blip.",
        "If it recurs, mock or stub the external dependency in this test layer.",
    ],
    Category.ENVIRONMENT: [
        "Diff the CI environment (env vars, secrets, installed packages, browser builds) against a passing run.",
        "Make missing configuration fail fast in setup with a clear message.",
        "Pin tool and dependency versions in the pipeline.",
    ],
    Category.INFRA: [
        "Check agent resources (memory, disk, CPU) and container limits around the failure time.",
        "Reduce parallel workers or split the job; look for leaks in long-running suites.",
        "Escalate to the CI/platform owners if several unrelated suites fail the same way.",
    ],
    Category.SETUP_TEARDOWN: [
        "Fix the fixture/hook first: every test depending on it is blocked, not necessarily broken.",
        "Check test-data seeding, database migrations and leftover state from previous tests.",
        "Make teardown idempotent so a failed setup does not cascade.",
    ],
    Category.UNKNOWN: [
        "Read the full stack trace and attachments (screenshots, traces, logs) for the first failing frame.",
        "If the top frame is in product code, treat it as a product bug; otherwise review the test.",
        "Add a clearer assertion message so future failures are categorised automatically.",
    ],
}


def next_steps(category: Category) -> list[str]:
    return NEXT_STEPS[category]
