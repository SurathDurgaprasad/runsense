import json
import re

import pytest

from runsense.analysis import analyze
from runsense.gate import evaluate_gate
from runsense.loader import load_runs
from runsense.report import render_html, render_json, render_markdown


@pytest.fixture(scope="module")
def analysis():
    from conftest import RUNS
    return analyze(load_runs([str(RUNS)]))


def test_json_report_is_valid_and_complete(analysis):
    data = json.loads(render_json(analysis))
    assert set(data) >= {"summary", "clusters", "flaky", "new_failures", "known_failures", "trends", "quarantine"}
    assert data["summary"]["runs_analyzed"] == 6


def test_markdown_report_for_pr_comment(analysis):
    gate = evaluate_gate(analysis, max_new_failures=0)
    md = render_markdown(analysis, gate=gate)
    assert md.startswith("## ")
    assert "Gate FAILED" in md
    assert "| Category |" in md
    assert "New failures" in md and "Flaky tests" in md
    assert "<details>" in md
    # every new failure is listed
    for f in analysis.new_failures:
        assert f["name"] in md
    assert "|" not in md.split("\n")[0]


def test_markdown_escapes_pipes_in_messages(analysis):
    analysis.new_failures[0]["message"] = "a | b"
    md = render_markdown(analysis)
    assert "a \\| b" in md


def test_html_report_is_self_contained(analysis):
    html = render_html(analysis)
    assert html.lstrip().lower().startswith("<!doctype html>")
    # no external resources: no http(s) src/href, no @import
    assert not re.search(r"""(src|href)\s*=\s*["']https?://""", html, re.I)
    assert "@import" not in html
    for section in ("Summary", "Failure clusters", "Flaky tests", "New failures", "Trend"):
        assert section in html
    assert "<svg" in html  # trend chart is inline SVG
    for c in analysis.clusters:
        assert c.id in html


def test_html_escapes_untrusted_messages(analysis):
    analysis.clusters[0].sample_message = "<script>alert(1)</script>"
    html = render_html(analysis)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_html_handles_empty_analysis():
    from helpers import make_run
    html = render_html(analyze([make_run(1, {"t::ok": "P"})]))
    assert "No failures" in html
