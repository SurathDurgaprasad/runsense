"""Turn an error message into a stable signature so the same failure groups together.

Volatile parts (numbers, durations, IDs, IPs, paths, quoted literal values) are masked;
the *shape* of the error is kept. Quoted selectors/locators are kept because they
usually identify the broken element, which is what an engineer wants grouped.
"""
from __future__ import annotations

import hashlib
import re

_RULES: list[tuple[re.Pattern, str]] = [
    (re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I), "<uuid>"),
    (re.compile(r"\b0x[0-9a-f]+\b", re.I), "<hex>"),
    (re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}(?::\d+)?\b"), "<ip>"),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?"), "<ts>"),
    (re.compile(r"https?://[^\s'\"]+"), lambda m: _host_only(m.group(0))),
    (re.compile(r"(?:[A-Za-z]:)?(?:[\\/][\w.\-]+){2,}[\\/]?([\w.\-]+)"), r"<path>/\1"),
    (re.compile(r"\b\d+(?:\.\d+)?\s?(?:ms|s|sec|seconds|minutes)\b"), "<dur>"),
    (re.compile(r"\b\d+(?:\.\d+)?\b"), "<n>"),
    (re.compile(r"\s+"), " "),
]


def _host_only(url: str) -> str:
    m = re.match(r"(https?://[^/:\s]+)", url)
    return (m.group(1) if m else url) + "/<path>"


def normalise(message: str) -> str:
    text = (message or "").strip().splitlines()[0] if message and message.strip() else ""
    # Playwright puts the useful locator on a later line; keep a compact multi-line view.
    if message and "Locator:" in message:
        loc = re.search(r"Locator:\s*(.+)", message)
        if loc:
            text = f"{text} | locator {loc.group(1).strip()}"
    for pattern, repl in _RULES:
        text = pattern.sub(repl, text)
    return text.strip()


def error_type(message: str) -> str:
    m = re.match(r"\s*([A-Za-z_][\w.]*(?:Error|Exception|Failure|Timeout))\b", message or "")
    if m:
        return m.group(1).split(".")[-1]
    if message and message.lower().startswith("image not found"):
        return "ImageNotFound"
    return ""


def signature(message: str) -> str:
    return hashlib.sha1(normalise(message).encode()).hexdigest()[:10]
