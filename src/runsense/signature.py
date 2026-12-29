"""Error-signature normalisation used to cluster failures.

Volatile tokens (numbers, hex, uuids, paths, urls, timestamps, line numbers,
quoted ids) are replaced with placeholders so the "same" failure produces the
same signature across tests and runs.
"""

from __future__ import annotations

import re

MAX_SIGNATURE = 200

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
_TS = re.compile(
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2}(\.\d+)?)?(z|[+-]\d{2}:?\d{2})?(?![\w])"
    r"|\b\d{4}-\d{2}-\d{2}\b|\b\d{2}:\d{2}:\d{2}(\.\d+)?\b",
    re.I,
)
_URL = re.compile(r"\b[a-z][a-z0-9+.-]*://[^\s'\"<>)]+", re.I)
_WINPATH = re.compile(r"\b[a-z]:\\[^\s'\"<>:]*", re.I)
_POSIXPATH = re.compile(r"(?<![\w.])(?:\.{0,2}/[\w.@-]+){2,}/?")
_HEX = re.compile(r"\b0x[0-9a-f]+\b|\b[0-9a-f]{8,}\b", re.I)
_NUM = re.compile(r"\d+(\.\d+)?")
_WS = re.compile(r"\s+")
_EXC_LINE = re.compile(r"^\s*(?:[\w.$]+\.)?(\w*(?:Error|Exception|Failure|Timeout)\w*)\b[:\s]", re.M)


def normalize_message(text: str | None) -> str:
    """Normalise a failure message into a stable, comparable form."""
    if not text:
        return ""
    s = _ANSI.sub("", text)
    s = _UUID.sub("<uuid>", s)
    s = _TS.sub("<ts>", s)
    s = _URL.sub("<url>", s)
    s = _WINPATH.sub("<path>", s)
    s = _POSIXPATH.sub("<path>", s)
    s = _HEX.sub("<hex>", s)
    s = _NUM.sub("<n>", s)
    s = _WS.sub(" ", s).strip().lower()
    return s


def _first_meaningful_line(text: str) -> str:
    for line in _ANSI.sub("", text).splitlines():
        line = line.strip()
        if line and not line.lower().startswith("traceback"):
            return line
    return ""


def signature_for(message: str | None, stack_trace: str | None) -> str:
    """Build a clustering signature from a message (or the stack trace if empty)."""
    source = message if message and message.strip() else (stack_trace or "")
    line = _first_meaningful_line(source)
    if not line and stack_trace:
        line = _first_meaningful_line(stack_trace)
    sig = normalize_message(line)
    return sig[:MAX_SIGNATURE] if sig else "<no message>"
