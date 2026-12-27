"""Optional LLM triage summary behind a small interface.

Off by default. Enabled with ``--llm-summary``; needs ANTHROPIC_API_KEY in the
environment and the optional ``anthropic`` package (``pip install
runsense[llm]``). Only the summary, cluster signatures, test ids and short
messages are sent - never stack traces or attachments. Tests inject a fake
client, so no network call is made in the suite.
"""

from __future__ import annotations

import os
from typing import Any, Protocol

from .analysis import Analysis

DEFAULT_MODEL = "claude-opus-5-5"


class LLMUnavailable(RuntimeError):
    """No API key, or the anthropic package is not installed."""


class Summarizer(Protocol):
    def summarize(self, analysis: Analysis) -> str | None: ...


def build_prompt(analysis: Analysis, max_clusters: int = 8) -> str:
    s = analysis.summary
    lines = [
        "You are helping a developer triage CI test failures. Write a short plain-text summary "
        "(at most 5 sentences): what is most likely broken, what is probably noise (flaky or infra), "
        "and what to look at first. Do not invent details beyond the data below.",
        "",
        f"Tests: {s['tests']}, failed: {s['failed']}, errors: {s['error']}, flaky: {s['flaky']}, "
        f"new failures: {s['new_failures']}, known failures: {s['known_failures']}.",
        "Clusters (highest impact first):",
    ]
    for c in analysis.clusters[:max_clusters]:
        lines.append(f"- [{c.category}, owner guess {c.suspected_owner}, {c.occurrences} tests, "
                     f"{'new' if c.is_new else 'known'}] {c.signature} :: tests {', '.join(c.test_ids[:5])}")
    if analysis.flaky:
        lines.append("Flaky tests: " + ", ".join(f"{f.test_id} ({f.score:.2f})" for f in analysis.flaky[:10]))
    return "\n".join(lines)


class AnthropicSummarizer:
    def __init__(self, api_key: str | None = None, model: str | None = None, client: Any = None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key and client is None:
            raise LLMUnavailable("ANTHROPIC_API_KEY is not set; the LLM summary is disabled")
        self.model = model or os.environ.get("RUNSENSE_LLM_MODEL") or DEFAULT_MODEL
        self._client = client

    def _get_client(self) -> Any:
        if self._client is None:
            try:
                import anthropic  # optional dependency
            except ImportError as exc:
                raise LLMUnavailable("install the optional 'anthropic' package: pip install runsense[llm]") from exc
            self._client = anthropic.Anthropic(api_key=self.api_key)
        return self._client

    def summarize(self, analysis: Analysis) -> str | None:
        response = self._get_client().beta.messages.create(
            model=self.model,
            max_tokens=2048,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": build_prompt(analysis)}],
        )
        if getattr(response, "stop_reason", None) == "refusal":
            return None
        text = "".join(getattr(b, "text", "") for b in response.content if getattr(b, "type", "") == "text")
        return text.strip() or None
