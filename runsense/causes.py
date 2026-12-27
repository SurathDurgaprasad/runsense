"""Rule-based first-pass diagnosis. Works offline; an LLM (see llm.py) can refine it.

Rules are ordered: the first match wins, so more specific rules sit above general ones.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Diagnosis:
    category: str
    label: str
    likely_cause: str
    suggested_fix: str
    confidence: float


_R = lambda p: re.compile(p, re.I | re.S)  # noqa: E731

RULES: list[tuple[re.Pattern, Diagnosis]] = [
    (_R(r"\b(401|403)\b|unauthori[sz]ed|forbidden|invalid token|token expired|access denied"),
     Diagnosis("auth", "Authentication / permissions",
               "The test user's session, token or role was rejected. Often an expired test token, a rotated secret, or a role change on the test account.",
               "Refresh the test credentials in your secret store, log in via API in a fixture instead of the UI, and assert the role before the test starts.", 0.8)),
    (_R(r"\b5\d\d\b.*(server error|service unavailable|bad gateway|gateway timeout)|(server error|service unavailable|bad gateway)"),
     Diagnosis("server-error", "Backend returned 5xx",
               "A service behind the app failed during the run. Usually a deployment in progress, an unhealthy dependency or a real backend bug.",
               "Check the service logs for the same timestamp; add a health-check gate before the suite starts so outages fail fast as 'environment'.", 0.75)),
    (_R(r"\bECONNREFUSED\b|ERR_CONNECTION_REFUSED|connection ?refused|ConnectionResetError|ConnectionError|\bECONNRESET\b|\bENOTFOUND\b|getaddrinfo|name or service not known|ERR_NAME_NOT_RESOLVED|network is unreachable|\bSSL\b|certificate verify"),
     Diagnosis("network", "Network / environment unreachable",
               "The app or a dependency was not reachable from the test runner. The environment was down, still starting, or DNS/proxy settings were wrong.",
               "Add a wait-for-healthy step before tests, confirm the base URL and proxy for this environment, and quarantine the run instead of the tests.", 0.85)),
    (_R(r"ModuleNotFoundError|ImportError|Cannot find module|No such file or directory|FileNotFoundError|ENOENT|KeyError: '[A-Z][A-Z0-9_]{3,}'|environment variable|is not set|command not found"),
     Diagnosis("environment", "Environment / configuration",
               "Something the test needs on the runner is missing: a package, file, env variable or secret. This is a pipeline problem, not a product bug.",
               "Pin the dependency in requirements or the image, check the CI secret or env var is defined for this job, and fail fast with a clear message in a session fixture.", 0.8)),
    (_R(r"image not found|imagenotfound|could not find image|no image found"),
     Diagnosis("image-match", "Image not found (image-based automation)",
               "The reference image did not match the screen. Common causes are a UI change, a different resolution or scaling, font rendering, or the screen not being ready yet.",
               "Recapture the image at the SUT's resolution, lower the tolerance only slightly, add a WaitFor on a stable anchor first, or switch that step to OCR/text search.", 0.8)),
    (_R(r"NoSuchElement|Unable to locate element|toBeVisible|toBeAttached|locator\.|Locator:|strict mode violation|element is not attached|stale element|not clickable|element .* (not|isn't) (visible|interactable)|resolved to \d+ elements"),
     Diagnosis("locator", "Element / locator problem",
               "The element the test looks for wasn't there, wasn't unique, or wasn't ready. Usually a UI change (renamed id, new markup) or a race with rendering.",
               "Prefer role/test-id locators over CSS, wait for the element's state rather than sleeping, and check the last UI commit for renamed attributes.", 0.75)),
    (_R(r"timeout|timed out|TimeoutError|exceeded .* ms|waiting for"),
     Diagnosis("timeout", "Timeout / slow response",
               "Something took longer than the test allowed. Either the app got slower, the environment was overloaded, or the test waits on a condition that never becomes true.",
               "Check the step's duration trend; replace fixed waits with explicit conditions; if the app really got slower, raise it as a performance issue instead of raising the timeout.", 0.7)),
    (_R(r"deadlock|lock wait timeout|duplicate key|unique constraint|IntegrityError|OperationalError|already exists|foreign key"),
     Diagnosis("data-state", "Test data / shared state",
               "Tests are colliding on shared data or the database was left in an unexpected state by an earlier test or run.",
               "Give each test its own data (unique ids per run), clean up in teardown, and avoid running data-dependent tests in parallel against one account.", 0.7)),
    (_R(r"TypeError|NullPointerException|undefined is not|Cannot read propert|AttributeError|NoneType|KeyError|IndexError|ReferenceError"),
     Diagnosis("code-defect", "Code defect / contract change",
               "Code hit a value it didn't expect: a missing field, null, or wrong type. Often an API response changed shape, or the test helper itself has a bug.",
               "Look at the top stack frame: if it's in product code, raise a bug; if it's in a test helper, update it for the new response shape and add a schema check.", 0.65)),
    (_R(r"AssertionError|assert |expected .* (but|to) |Expected:|toEqual|toBe\(|toHaveText|ComparisonFailure"),
     Diagnosis("assertion", "Assertion / wrong value",
               "The app returned a different value than the test expected. Either a real regression, a changed requirement, or test data that drifted.",
               "Compare expected vs actual: if the new value is correct, update the test and its data; if not, raise a bug with the run link and the two values.", 0.6)),
]

UNKNOWN = Diagnosis("unknown", "Needs a human look",
                    "The message doesn't match a known pattern.",
                    "Open the trace and the first failing step; once understood, add a rule so it is recognised next time.", 0.2)


def classify(message: str, trace: str = "") -> Diagnosis:
    text = f"{message}\n{trace[:2000]}" if trace else (message or "")
    for pattern, diag in RULES:
        if pattern.search(text):
            return diag
    return UNKNOWN


_SUBJECTS = [
    re.compile(r"Locator:\s*(.+)"),
    re.compile(r"waiting for (getBy\w+\(.+?\)|locator\(.+?\))"),
    re.compile(r"selector\s+('[^']+'|\"[^\"]+\")"),
    re.compile(r"(?i)image not found:\s*([\w.\-]+)"),
    re.compile(r"(?i)environment variable\s+([A-Z][A-Z0-9_]+)"),
    re.compile(r"KeyError: '([A-Z][A-Z0-9_]{3,})'"),
    re.compile(r"host='([^']+)'"),
    re.compile(r"https?://([^/\s:'\"]+)"),
    re.compile(r"\bassert\s+(.+?)\s*$", re.M),
    re.compile(r'because "([\w.]+)" is null'),
    re.compile(r"\((reading '[^']+')\)"),
]


def subject_of(message: str) -> str:
    """The detail that identifies *what* broke: a locator, image, env var, host or compared values."""
    for p in _SUBJECTS:
        m = p.search(message or "")
        if m:
            val = m.group(1).strip()[:80]
            return f"{val} is null" if p.pattern.startswith("because") else val
    return ""
