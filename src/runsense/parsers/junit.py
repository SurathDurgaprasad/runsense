"""JUnit XML parser (generic, Maven Surefire, pytest --junitxml, nested testsuites).

Handles <testsuites> or <testsuite> roots, arbitrarily nested <testsuite>
elements, <failure>/<error>/<skipped>, and Surefire rerun elements:
<flakyFailure>/<flakyError> (passed after rerun -> FLAKY) and
<rerunFailure>/<rerunError> (still failing after reruns). Each rerun element
counts as one retry.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from ..model import Run, Status, TestResult
from .common import ParseError, first_line, meta_value, to_iso

_SETUP = re.compile(r"(failed on|error at|during) setup|setUpClass|@Before", re.I)
_TEARDOWN = re.compile(r"(failed on|error at|during) teardown|tearDownClass|@After", re.I)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _float(value: str | None) -> float:
    try:
        return float((value or "0").replace(",", ""))
    except ValueError:
        return 0.0


def _collect_properties(root: ET.Element) -> dict[str, str]:
    props: dict[str, str] = {}
    for el in root.iter():
        if _local(el.tag) == "property":
            name = el.get("name")
            if name and name not in props:
                props[name] = el.get("value") if el.get("value") is not None else (el.text or "")
    return props


def _first_timestamp(root: ET.Element) -> str | None:
    for el in root.iter():
        if _local(el.tag) in ("testsuite", "testsuites") and el.get("timestamp"):
            return to_iso(el.get("timestamp"))
    return None


def _body(el: ET.Element) -> str | None:
    st = next((c for c in el if _local(c.tag) == "stackTrace"), None)
    text = st.text if st is not None else el.text
    return text.strip() if text and text.strip() else None


def _case(el: ET.Element, suite_name: str, suite_file: str | None, run: Run) -> TestResult:
    classname = el.get("classname") or ""
    name = el.get("name") or "<unnamed>"
    suite = classname or suite_name or "junit"
    status = Status.PASSED
    message = stack = None
    retries = 0
    flaky_seen = False
    flaky_message = flaky_stack = None
    for child in el:
        tag = _local(child.tag)
        if tag in ("failure", "error"):
            status = Status.FAILED if tag == "failure" else Status.ERROR
            stack = _body(child)
            message = child.get("message") or first_line(stack) or child.get("type")
        elif tag == "skipped" and status == Status.PASSED:
            status = Status.SKIPPED
            message = child.get("message") or first_line(child.text)
        elif tag in ("flakyFailure", "flakyError"):
            retries += 1
            flaky_seen = True
            if flaky_message is None:
                flaky_stack = _body(child)
                flaky_message = child.get("message") or first_line(flaky_stack)
        elif tag in ("rerunFailure", "rerunError"):
            retries += 1
    if status == Status.PASSED and flaky_seen:
        status = Status.FLAKY
        message, stack = flaky_message, flaky_stack
    phase = None
    if status.is_failure and message:
        if _SETUP.search(message):
            phase = "setup"
        elif _TEARDOWN.search(message):
            phase = "teardown"
    return TestResult(
        suite=suite,
        test_id=f"{suite}::{name}",
        name=name,
        status=status,
        file=el.get("file") or suite_file,
        duration=_float(el.get("time")),
        message=message,
        stack_trace=stack,
        retries=retries,
        run_id=run.run_id,
        timestamp=to_iso(el.get("timestamp")) or run.timestamp,
        source_format="junit",
        phase=phase,
    )


def _walk(el: ET.Element, suite_name: str, suite_file: str | None, run: Run) -> None:
    for child in el:
        tag = _local(child.tag)
        if tag == "testsuite":
            _walk(child, child.get("name") or suite_name, child.get("file") or suite_file, run)
        elif tag == "testcase":
            run.results.append(_case(child, suite_name, suite_file, run))


def parse(path: Path) -> list[Run]:
    try:
        root = ET.parse(path).getroot()
    except (ET.ParseError, OSError) as exc:
        raise ParseError(f"{path}: invalid JUnit XML ({exc})") from exc
    if _local(root.tag) not in ("testsuites", "testsuite"):
        raise ParseError(f"{path}: root element <{_local(root.tag)}> is not <testsuites>/<testsuite>")
    props = _collect_properties(root)
    run = Run(
        run_id=meta_value(props, "run_id"),
        timestamp=_first_timestamp(root),
        commit=meta_value(props, "commit"),
        branch=meta_value(props, "branch"),
        config=meta_value(props, "config"),
        source=str(path),
    )
    if _local(root.tag) == "testsuite":
        _walk(root, root.get("name") or "", root.get("file"), run)
    else:
        _walk(root, root.get("name") or "", root.get("file"), run)
    return [run]
