"""Parsers for common test-result formats. Each returns a list[TestResult].

Supported:
  junit        JUnit / xUnit XML (Maven Surefire, pytest --junitxml, Jest, Cypress, Robot via xunit, etc.)
  playwright   Playwright JSON reporter output (--reporter=json), retries folded into one result
  pytest-json  pytest-json-report plugin output
  eggplant     Eggplant Functional LogFile.txt (tab-separated Time/Message/Text)
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from xml.etree import ElementTree as ET

from .model import Status, TestResult
from .signature import error_type

MAX_BYTES = 25 * 1024 * 1024


def _read(path: Path) -> str:
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name} is larger than {MAX_BYTES // (1024 * 1024)} MB")
    return path.read_text(encoding="utf-8", errors="replace")


def detect_format(path: Path, text: str | None = None) -> str:
    text = _read(path) if text is None else text
    head = text.lstrip()[:4000]
    if head.startswith("<"):
        if "<testsuite" in head or "<testcase" in head:
            return "junit"
    if head.startswith("{"):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict):
            if "suites" in data and ("config" in data or "stats" in data):
                return "playwright"
            if isinstance(data.get("tests"), list) and data["tests"] and "nodeid" in data["tests"][0]:
                return "pytest-json"
    first = head.splitlines()[0] if head else ""
    if first.split("\t")[:2] == ["Time", "Message"]:
        return "eggplant"
    raise ValueError(f"Unrecognised result format: {Path(path).name}")


def parse_file(path: Path, run_id: str) -> list[TestResult]:
    path = Path(path)
    text = _read(path)
    fmt = detect_format(path, text)
    parser = {"junit": parse_junit, "playwright": parse_playwright,
              "pytest-json": parse_pytest_json, "eggplant": parse_eggplant}[fmt]
    try:
        results = parser(text, run_id, source=path.name)
    except (ET.ParseError, json.JSONDecodeError, KeyError, TypeError, AttributeError) as e:
        raise ValueError(f"{path.name} looks like {fmt} but could not be read: {e}") from e
    for r in results:
        r.source_format = fmt
        if r.status.is_bad and not r.error_type:
            r.error_type = error_type(r.message)
    return results


# --------------------------------------------------------------------------- JUnit
def parse_junit(text: str, run_id: str, source: str = "") -> list[TestResult]:
    # defusedxml-equivalent hardening: refuse DTDs/entities outright.
    if re.search(r"<!DOCTYPE|<!ENTITY", text[:2000], re.I):
        raise ValueError("JUnit file contains a DTD/entity declaration; refusing to parse")
    root = ET.fromstring(text.encode("utf-8"))
    out: list[TestResult] = []
    for case in root.iter("testcase"):
        cls = case.get("classname", "") or ""
        name = case.get("name", "") or "unnamed"
        status, message, trace, etype = Status.PASSED, "", "", ""
        for tag, st in (("failure", Status.FAILED), ("error", Status.ERROR), ("skipped", Status.SKIPPED)):
            el = case.find(tag)
            if el is not None:
                status = st
                trace = (el.text or "").strip()
                message = el.get("message") or (trace.splitlines()[-1] if trace else "")
                etype = (el.get("type") or "").split(".")[-1]
                break
        suite = cls.rsplit(".", 1)[0] if "." in cls else cls
        out.append(TestResult(
            test_id=f"{cls}::{name}" if cls else name, name=name, status=status, run_id=run_id,
            suite=suite, file=case.get("file", ""), message=message, trace=trace,
            duration_s=float(case.get("time") or 0), error_type=etype,
        ))
    return out


# --------------------------------------------------------------------------- Playwright
_PW_FINAL = {"passed": Status.PASSED, "failed": Status.FAILED, "timedOut": Status.FAILED,
             "interrupted": Status.ERROR, "skipped": Status.SKIPPED}


def parse_playwright(text: str, run_id: str, source: str = "") -> list[TestResult]:
    data = json.loads(text)
    out: list[TestResult] = []

    def walk(suite: dict, path: list[str]):
        title = suite.get("title", "")
        here = path + ([title] if title else [])
        for spec in suite.get("specs", []):
            for test in spec.get("tests", []):
                results = test.get("results", []) or [{}]
                final = results[-1]
                status = _PW_FINAL.get(final.get("status", "skipped"), Status.ERROR)
                failed_attempts = [r for r in results if r.get("status") in ("failed", "timedOut")]
                err_src = final if final.get("error") else (failed_attempts[0] if failed_attempts else {})
                err = err_src.get("error") or {}
                project = test.get("projectName", "")
                tid = " > ".join(here + [spec.get("title", "")]) + (f" [{project}]" if project else "")
                out.append(TestResult(
                    test_id=tid, name=spec.get("title", ""), status=status, run_id=run_id,
                    suite=" > ".join(here), file=spec.get("file", suite.get("file", "")),
                    message=_strip_ansi(err.get("message", "")), trace=_strip_ansi(err.get("stack", "")),
                    duration_s=sum(r.get("duration", 0) for r in results) / 1000.0,
                    retries_failed=len(failed_attempts) - (1 if status.is_bad else 0),
                    extra={"project": project},
                ))
        for child in suite.get("suites", []):
            walk(child, here)

    for s in data.get("suites", []):
        walk(s, [])
    return out


def _strip_ansi(s: str) -> str:
    return re.sub(r"\x1b\[[0-9;]*m", "", s or "")


# --------------------------------------------------------------------------- pytest-json-report
_PY = {"passed": Status.PASSED, "failed": Status.FAILED, "error": Status.ERROR,
       "skipped": Status.SKIPPED, "xfailed": Status.SKIPPED, "xpassed": Status.PASSED}


def parse_pytest_json(text: str, run_id: str, source: str = "") -> list[TestResult]:
    data = json.loads(text)
    out = []
    for t in data.get("tests", []):
        nodeid = t.get("nodeid", "")
        phase = next((t[p] for p in ("call", "setup", "teardown") if isinstance(t.get(p), dict) and t[p].get("crash")), t.get("call") or {})
        crash = phase.get("crash") or {}
        longrepr = phase.get("longrepr") or ""
        out.append(TestResult(
            test_id=nodeid, name=nodeid.split("::")[-1], status=_PY.get(t.get("outcome"), Status.ERROR),
            run_id=run_id, suite=nodeid.split("::")[0], file=crash.get("path", nodeid.split("::")[0]),
            message=crash.get("message", ""), trace=longrepr if isinstance(longrepr, str) else json.dumps(longrepr),
            duration_s=float((t.get("call") or {}).get("duration", 0)),
        ))
    return out


# --------------------------------------------------------------------------- Eggplant
def parse_eggplant(text: str, run_id: str, source: str = "") -> list[TestResult]:
    out: list[TestResult] = []
    current = None
    lines = text.splitlines()[1:]
    for line in lines:
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        _, kind, msg = parts[0], parts[1].strip().upper(), "\t".join(parts[2:]).strip()
        if kind == "START":
            m = re.search(r"Running\s+(.+?)(?:\.script)?$", msg)
            name = m.group(1) if m else msg
            current = TestResult(test_id=name, name=name, status=Status.PASSED, run_id=run_id,
                                 suite="Eggplant", file=f"{name}.script")
            current.extra["log"] = []
            out.append(current)
        elif current is not None:
            current.extra["log"].append(f"{kind}\t{msg}")
            if kind in ("FAILURE", "ERROR", "EXCEPTION") and not current.status.is_bad:
                current.status = Status.FAILED if kind == "FAILURE" else Status.ERROR
                current.message = msg
            if kind == "END":
                m = re.search(r"after\s+([\d.]+)\s+seconds", msg)
                if m:
                    current.duration_s = float(m.group(1))
                current.trace = "\n".join(current.extra.pop("log"))
                current = None
    for r in out:
        if "log" in r.extra:
            r.trace = "\n".join(r.extra.pop("log"))
    return out
