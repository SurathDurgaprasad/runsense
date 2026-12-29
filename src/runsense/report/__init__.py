"""Report renderers: HTML (self-contained), JSON and Markdown (PR comments)."""

from __future__ import annotations

import json
from pathlib import Path

from ..analysis import Analysis
from .html import render_html
from .markdown import render_markdown

__all__ = ["render_html", "render_json", "render_markdown", "write_report"]


def render_json(analysis: Analysis, gate=None) -> str:
    data = analysis.to_dict()
    if gate is not None:
        data["gate"] = gate.to_dict()
    return json.dumps(data, indent=2, default=str) + "\n"


def write_report(path: str | Path, text: str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p
