"""Playwright JSON reporter parser (`--reporter=json`).

Every (spec, project) pair becomes one test. Playwright's own test status is
honoured: "flaky" (failed then passed on retry) -> FLAKY, "unexpected" ->
FAILED (ERROR when the last attempt was "interrupted"), "skipped" -> SKIPPED,
"expected" -> PASSED. Attachments from every attempt are kept (paths only).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..model import Run, Status, TestResult
from .common import ParseError, meta_value, strip_ansi, to_iso


def _error_of(result: dict[str, Any]) -> dict[str, Any] | None:
    if result.get("error"):
        return result["error"]
    errors = result.get("errors") or []
    return errors[0] if errors else None


def _test(spec: dict, test: dict, titles: list[str], file: str, run: Run) -> TestResult:
    results = test.get("results") or []
    project = test.get("projectName") or test.get("projectId") or ""
    pw_status = test.get("status")
    last = results[-1] if results else {}
    if pw_status == "flaky":
        status = Status.FLAKY
    elif pw_status == "skipped":
        status = Status.SKIPPED
    elif pw_status == "unexpected":
        status = Status.ERROR if last.get("status") == "interrupted" else Status.FAILED
    else:
        status = Status.SKIPPED if last.get("status") == "skipped" else Status.PASSED

    failing = [r for r in results if r.get("status") in ("failed", "timedOut", "interrupted")]
    pick = failing[-1] if failing and status != Status.FLAKY else (failing[0] if failing else None)
    err = _error_of(pick) if pick else None
    message = strip_ansi(err.get("message")) if err else None
    if message:
        message = message.strip()
    stack = strip_ansi(err.get("stack")) if err else None
    if status == Status.SKIPPED and not message:
        notes = [a.get("description") for a in test.get("annotations") or [] if a.get("type") == "skip"]
        message = next((n for n in notes if n), None)

    attachments = [a["path"] for r in results for a in (r.get("attachments") or []) if a.get("path")]
    inner = titles[1:] + [spec.get("title", "<unnamed>")]
    label = " > ".join(inner)
    suffix = f" [{project}]" if project else ""
    return TestResult(
        suite=" > ".join(titles) or file,
        test_id=f"{file}::{label}{suffix}",
        name=spec.get("title", "<unnamed>"),
        status=status,
        file=file,
        duration=sum(float(r.get("duration") or 0) for r in results) / 1000.0,
        message=message,
        stack_trace=stack,
        retries=max((int(r.get("retry") or 0) for r in results), default=0),
        run_id=run.run_id,
        timestamp=to_iso(results[0].get("startTime")) if results else run.timestamp,
        attachments=attachments,
        source_format="playwright",
    )


def _walk(suite: dict, titles: list[str], run: Run) -> None:
    title = suite.get("title") or ""
    chain = titles + ([title] if title else [])
    file = suite.get("file") or (chain[0] if chain else "")
    for spec in suite.get("specs") or []:
        for test in spec.get("tests") or []:
            run.results.append(_test(spec, test, chain, spec.get("file") or file, run))
    for child in suite.get("suites") or []:
        _walk(child, chain, run)


def looks_like(data: Any) -> bool:
    return isinstance(data, dict) and isinstance(data.get("suites"), list) and "config" in data


def parse_data(data: dict, path: Path) -> list[Run]:
    if not looks_like(data):
        raise ParseError(f"{path}: not a Playwright JSON report")
    meta = (data.get("config") or {}).get("metadata") or {}
    run = Run(
        run_id=meta_value(meta, "run_id"),
        timestamp=to_iso((data.get("stats") or {}).get("startTime")),
        commit=meta_value(meta, "commit"),
        branch=meta_value(meta, "branch"),
        config=meta_value(meta, "config"),
        source=str(path),
    )
    for suite in data["suites"]:
        _walk(suite, [], run)
    return [run]
