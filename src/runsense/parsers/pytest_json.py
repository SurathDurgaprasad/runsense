"""pytest-json-report parser (`pytest --json-report`).

Entries with outcome "rerun" (pytest-rerunfailures) are folded into the final
entry for the same nodeid and counted as retries; a pass after reruns -> FLAKY.
xfailed -> SKIPPED, xpassed -> PASSED.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..model import Run, Status, TestResult
from .common import ParseError, meta_value, to_iso

_OUTCOMES = {
    "passed": Status.PASSED, "failed": Status.FAILED, "error": Status.ERROR,
    "skipped": Status.SKIPPED, "xfailed": Status.SKIPPED, "xpassed": Status.PASSED,
}
_STAGES = ("setup", "call", "teardown")


def looks_like(data: Any) -> bool:
    return (
        isinstance(data, dict) and isinstance(data.get("tests"), list)
        and all(isinstance(t, dict) and "nodeid" in t for t in data["tests"])
        and ("summary" in data or "created" in data)
    )


def _failed_stage(entry: dict) -> tuple[str | None, dict | None]:
    for stage in _STAGES:
        info = entry.get(stage)
        if isinstance(info, dict) and info.get("outcome") == "failed":
            return stage, info
    return None, None


def _longrepr_text(value: Any) -> str | None:
    if value is None:
        return None
    return value if isinstance(value, str) else str(value)


def _build(nodeid: str, entries: list[dict], run: Run) -> TestResult:
    reruns = [e for e in entries if e.get("outcome") == "rerun"]
    finals = [e for e in entries if e.get("outcome") != "rerun"]
    final = finals[-1] if finals else entries[-1]
    status = _OUTCOMES.get(final.get("outcome", ""), Status.FAILED if final.get("outcome") == "rerun" else Status.ERROR)
    if status == Status.PASSED and reruns:
        status = Status.FLAKY

    source = final if status.is_failure else (reruns[0] if status == Status.FLAKY else final)
    stage, info = _failed_stage(source)
    message = stack = None
    if info:
        crash = info.get("crash") or {}
        message = crash.get("message")
        stack = _longrepr_text(info.get("longrepr"))
    elif status == Status.SKIPPED:
        for st in _STAGES:
            lr = (final.get(st) or {}).get("longrepr")
            if lr:
                message = _longrepr_text(lr)
                break
    phase = stage if status == Status.ERROR or stage in ("setup", "teardown") else None

    parts = nodeid.split("::")
    duration = sum(float((e.get(st) or {}).get("duration") or 0) for e in entries for st in _STAGES)
    return TestResult(
        suite="::".join(parts[:-1]) or parts[0],
        test_id=nodeid,
        name=parts[-1],
        status=status,
        file=parts[0],
        duration=duration,
        message=message,
        stack_trace=stack,
        retries=len(reruns),
        run_id=run.run_id,
        timestamp=run.timestamp,
        source_format="pytest-json",
        phase=phase,
    )


def parse_data(data: dict, path: Path) -> list[Run]:
    if not looks_like(data):
        raise ParseError(f"{path}: not a pytest-json-report file")
    env = data.get("environment") or {}
    run = Run(
        run_id=meta_value(env, "run_id"),
        timestamp=to_iso(data.get("created")),
        commit=meta_value(env, "commit"),
        branch=meta_value(env, "branch"),
        config=meta_value(env, "config"),
        source=str(path),
    )
    grouped: dict[str, list[dict]] = {}
    for entry in data["tests"]:
        grouped.setdefault(entry["nodeid"], []).append(entry)
    for nodeid, entries in grouped.items():
        run.results.append(_build(nodeid, entries, run))
    return [run]
