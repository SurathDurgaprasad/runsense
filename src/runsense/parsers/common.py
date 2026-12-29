"""Helpers shared by the parsers."""

from __future__ import annotations

import re
from datetime import datetime, timezone

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

# Metadata keys a pipeline can inject (JUnit <property>, Playwright config.metadata,
# pytest-json-report environment) so results from several tools share one run.
META_KEYS = {
    "run_id": ("runsense.run_id", "run_id", "ci.run_id"),
    "commit": ("runsense.commit", "commit", "git.commit", "GIT_COMMIT", "ci.commit"),
    "branch": ("runsense.branch", "branch", "git.branch", "GIT_BRANCH"),
    "config": ("runsense.config", "config", "ci.config"),
}


class ParseError(Exception):
    """A results file could not be read or is not a supported format."""


def strip_ansi(text: str | None) -> str | None:
    return ANSI.sub("", text) if text else text


def first_line(text: str | None) -> str | None:
    if not text:
        return None
    for line in text.splitlines():
        if line.strip():
            return line.strip()
    return None


def meta_value(meta: dict, field: str) -> str | None:
    for key in META_KEYS[field]:
        value = meta.get(key)
        if value not in (None, ""):
            return str(value)
    return None


_FORMATS = (
    "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S.%f %z", "%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M:%S",
)


def to_iso(value: str | float | int | None) -> str | None:
    """Normalise assorted timestamp formats to an ISO-8601 string with timezone (UTC assumed)."""
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(float(value), tz=timezone.utc).isoformat()
    text = str(value).strip().replace("Z", "+00:00")
    dt = None
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        for fmt in _FORMATS:
            try:
                dt = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def parse_duration(value: str | None) -> float:
    """Accept seconds ("12.5") or clock durations ("00:01:12", "01:12")."""
    if not value:
        return 0.0
    value = value.strip()
    if ":" in value:
        parts = [float(p) for p in value.split(":")]
        total = 0.0
        for p in parts:
            total = total * 60 + p
        return total
    try:
        return float(value)
    except ValueError:
        return 0.0
