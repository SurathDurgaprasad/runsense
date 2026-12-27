"""Format detection and dispatch to the individual parsers."""

from __future__ import annotations

import json
from pathlib import Path

from ..model import Run
from . import eggplant, junit, playwright, pytest_json
from .common import ParseError

FORMATS = ("junit", "playwright", "pytest-json", "eggplant-csv", "eggplant-log")

__all__ = ["FORMATS", "ParseError", "detect_format", "parse_file"]


def _head(path: Path, size: int = 4096) -> str:
    with path.open("rb") as fh:
        return fh.read(size).decode("utf-8", errors="replace").lstrip("﻿")


def detect_format(path: Path) -> str:
    path = Path(path)
    if not path.is_file():
        raise ParseError(f"{path}: file not found")
    suffix = path.suffix.lower()
    head = _head(path)
    if suffix == ".xml" or head.lstrip().startswith("<"):
        return "junit"
    if suffix == ".csv":
        first = head.splitlines()[0] if head else ""
        if "RunDate" in first and "Status" in first:
            return "eggplant-csv"
        raise ParseError(f"{path}: CSV is not an Eggplant RunHistory.csv")
    if suffix == ".json" or head.lstrip().startswith("{"):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ParseError(f"{path}: invalid JSON ({exc})") from exc
        if playwright.looks_like(data):
            return "playwright"
        if pytest_json.looks_like(data):
            return "pytest-json"
        raise ParseError(f"{path}: JSON is neither a Playwright nor a pytest-json-report file")
    if suffix in (".txt", ".log") and "\t" in head:
        return "eggplant-log"
    raise ParseError(f"{path}: unrecognised results format")


def parse_file(path: Path | str, fmt: str | None = None) -> list[Run]:
    path = Path(path)
    fmt = fmt or detect_format(path)
    if fmt == "junit":
        return junit.parse(path)
    if fmt in ("playwright", "pytest-json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ParseError(f"{path}: invalid JSON ({exc})") from exc
        mod = playwright if fmt == "playwright" else pytest_json
        return mod.parse_data(data, path)
    if fmt == "eggplant-csv":
        return eggplant.parse_csv(path)
    if fmt == "eggplant-log":
        return eggplant.parse_log(path)
    raise ParseError(f"unknown format {fmt!r}; expected one of {', '.join(FORMATS)}")
