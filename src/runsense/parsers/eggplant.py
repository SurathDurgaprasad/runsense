"""Eggplant Functional / DAI style results parser.

Real Eggplant result layouts vary by version and configuration, so runsense
supports one documented, assumed layout (see README "Eggplant format"):

    <Suite>.suite/Results/<Script>/RunHistory.csv
    <Suite>.suite/Results/<Script>/<YYYYMMDD_HHMMSS>/LogFile.txt

RunHistory.csv - one row per execution of the script:
    RunDate,Status,Duration,Errors,Warnings,Exceptions,LogFile[,RunID]
    RunDate   "2026-12-19 10:15:03 +0000"
    Status    Success | Failure | Error   (anything else -> error)
    Duration  "HH:MM:SS" or seconds
    LogFile   path to the run's LogFile.txt, relative to the CSV
    RunID     optional runsense extension: CI run id to join with other tools

LogFile.txt - tab-separated: timestamp, event, argument, details. Events used:
    START (details "Running <Script>.script (suite <Suite>)"), Error, Exception,
    Failure, Success, Warning, END (details "Duration HH:MM:SS").
"""

from __future__ import annotations

import csv
import re
from datetime import datetime
from pathlib import Path

from ..model import Run, Status, TestResult
from .common import ParseError, parse_duration, to_iso

_STATUS = {"success": Status.PASSED, "passed": Status.PASSED, "failure": Status.FAILED,
           "failed": Status.FAILED, "error": Status.ERROR}
_START = re.compile(r"Running\s+(?P<script>[\w.-]+?)(?:\.script)?\b(?:\s*\(suite\s+(?P<suite>[\w.-]+)\))?", re.I)
_DURATION = re.compile(r"Duration\s+([\d:.]+)", re.I)
_PROBLEM_EVENTS = ("error", "exception", "failure", "warning")


def _suite_from_path(path: Path) -> str:
    for parent in path.parents:
        if parent.name.endswith(".suite"):
            return parent.name[: -len(".suite")]
    for parent in path.parents:
        if parent.name.lower() == "results":
            return parent.parent.name or "eggplant"
    return "eggplant"


def _stamp(iso: str | None) -> str:
    if not iso:
        return "unknown"
    return datetime.fromisoformat(iso).strftime("%Y%m%d%H%M%S")


def _derived_run_id(suite: str, iso: str | None) -> str:
    return f"eggplant-{suite}-{_stamp(iso)}"


class _Log:
    def __init__(self) -> None:
        self.script: str | None = None
        self.suite: str | None = None
        self.start: str | None = None
        self.end: str | None = None
        self.duration: float | None = None
        self.events: list[tuple[str, str, str]] = []  # (iso, event, details)


def _read_log(path: Path) -> _Log:
    log = _Log()
    try:
        lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    except OSError as exc:
        raise ParseError(f"{path}: cannot read Eggplant log ({exc})") from exc
    for line in lines:
        if not line.strip():
            continue
        cols = line.split("\t")
        if len(cols) < 2:
            continue
        iso = to_iso(cols[0])
        event = cols[1].strip()
        details = " ".join(c.strip() for c in cols[2:] if c.strip())
        if iso and log.start is None:
            log.start = iso
        if iso:
            log.end = iso
        low = event.lower()
        if low == "start":
            m = _START.search(details)
            if m:
                log.script = m.group("script")
                log.suite = m.group("suite") or log.suite
        elif low == "end":
            m = _DURATION.search(details)
            if m:
                log.duration = parse_duration(m.group(1))
        log.events.append((iso or cols[0], event, details))
    if log.start is None:
        raise ParseError(f"{path}: no timestamped lines found in Eggplant log")
    return log


def _log_outcome(log: _Log) -> tuple[Status, str | None, str | None]:
    kinds = [e[1].lower() for e in log.events]
    if "failure" in kinds:
        status = Status.FAILED
    elif "exception" in kinds:
        status = Status.ERROR
    elif "error" in kinds:
        status = Status.FAILED
    elif "success" in kinds:
        status = Status.PASSED
    else:
        status = Status.ERROR
    message = None
    prefer = ("exception", "error") if status == Status.ERROR else ("error", "exception")
    for kind in prefer:
        message = next((d for _, e, d in log.events if e.lower() == kind and d), None)
        if message:
            break
    if message is None and status.is_failure:
        message = next((d for _, e, d in log.events if e.lower() == "failure"), None)
    problems = [f"{ts}  {e}  {d}" for ts, e, d in log.events if e.lower() in _PROBLEM_EVENTS]
    stack = "\n".join(problems) if problems else None
    return status, message, stack


def _log_duration(log: _Log) -> float:
    if log.duration is not None:
        return log.duration
    if log.start and log.end:
        return (datetime.fromisoformat(log.end) - datetime.fromisoformat(log.start)).total_seconds()
    return 0.0


def parse_log(path: Path) -> list[Run]:
    log = _read_log(path)
    suite = log.suite or _suite_from_path(path)
    script = log.script or (path.parent.parent.name if path.parent.parent else "script")
    status, message, stack = _log_outcome(log)
    run_id = _derived_run_id(suite, log.start)
    run = Run(run_id=run_id, timestamp=log.start, source=str(path))
    run.results.append(TestResult(
        suite=suite, test_id=f"{suite}/{script}", name=script, status=status, file=str(path),
        duration=_log_duration(log), message=message, stack_trace=stack, run_id=run_id,
        timestamp=log.start, source_format="eggplant",
    ))
    return [run]


def parse_csv(path: Path) -> list[Run]:
    script = path.parent.name
    suite = _suite_from_path(path)
    try:
        with path.open(newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.DictReader(fh))
    except (OSError, csv.Error) as exc:
        raise ParseError(f"{path}: cannot read RunHistory.csv ({exc})") from exc
    if not rows or "RunDate" not in rows[0] or "Status" not in rows[0]:
        raise ParseError(f"{path}: RunHistory.csv needs RunDate and Status columns")
    runs: list[Run] = []
    for row in rows:
        iso = to_iso(row.get("RunDate"))
        status = _STATUS.get((row.get("Status") or "").strip().lower(), Status.ERROR)
        message = stack = None
        log_rel = (row.get("LogFile") or "").strip()
        log_path = (path.parent / log_rel) if log_rel else None
        if log_path is not None and log_path.is_file():
            try:
                _, message, stack = _log_outcome(_read_log(log_path))
            except ParseError:
                message = stack = None
        if status.is_failure and not message:
            message = (f"{row.get('Errors') or 0} error(s), {row.get('Exceptions') or 0} exception(s) "
                       f"reported in RunHistory.csv")
        if not status.is_failure:
            message = stack = None
        run_id = (row.get("RunID") or "").strip() or _derived_run_id(suite, iso)
        run = Run(run_id=run_id, timestamp=iso, source=str(path))
        run.results.append(TestResult(
            suite=suite, test_id=f"{suite}/{script}", name=script, status=status,
            file=str(log_path) if log_path else str(path), duration=parse_duration(row.get("Duration")),
            message=message, stack_trace=stack, run_id=run_id, timestamp=iso, source_format="eggplant",
        ))
        runs.append(run)
    return runs
