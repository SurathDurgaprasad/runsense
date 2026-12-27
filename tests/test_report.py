import json
from runsense.analysis import analyse
from runsense.report import render_html, render_markdown, render_json
from tests.helpers import history, r


def _a():
    res = (history("cart::coupon", "PPPF", "TimeoutError: waited 30000ms for '#coupon-apply'")
           + history("login::sso", "PFPF", "Error: net::ERR_CONNECTION_REFUSED")
           + history("orders::total", "FFFF", "AssertionError: assert 1499.0 == 1529.0")
           + history("orders::ok", "PPPP"))
    return analyse(res, run_order=["r1", "r2", "r3", "r4"])


def test_markdown_standup_leads_with_numbers_and_sections():
    md = render_markdown(_a(), title="BazaarLane nightly")
    first = md.splitlines()[0]
    assert "BazaarLane nightly" in first
    assert "pass rate" in md.lower()
    assert "## New failures" in md and "cart::coupon" in md
    assert "## Flaky" in md and "login::sso" in md
    assert "## Still failing" in md and "orders::total" in md


def test_html_is_self_contained_and_escapes_messages():
    a = _a()
    a.clusters[0].sample_message = "<script>alert(1)</script>"
    html = render_html(a, title="BazaarLane nightly")
    assert html.startswith("<!DOCTYPE html>")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    assert "http://" not in html and "https://" not in html.replace("https://fonts", "")  # no external assets
    assert "login::sso" in html


def test_json_round_trips():
    data = json.loads(render_json(_a()))
    assert data["summary"]["runs"] == 4
    assert {c["category"] for c in data["clusters"]} >= {"timeout", "network", "assertion"}
    assert data["flaky"][0]["test_id"] == "login::sso"


def test_incidents_are_reported_separately():
    from tests.helpers import r as mk
    res = [mk(f"api::t{i}", s, f"r{j + 1}", "ConnectionRefusedError: refused" if s == "F" else "")
           for i in range(5) for j, s in enumerate("PFP")]
    a = analyse(res, run_order=["r1", "r2", "r3"])
    d = json.loads(render_json(a))
    assert d["incidents"][0]["run_id"] == "r2"
    assert "## Environment incidents" in render_markdown(a)
    assert "Environment incidents" in render_html(a)


def test_verdict_counts_tests_and_causes_and_markdown_is_single_line_per_item():
    md = render_markdown(_a())
    assert "1 test newly failing in r4, from 1 cause" in md
    from tests.helpers import r as mk
    a = analyse([mk("a", "P", "r1"), mk("a", "F", "r2", "Error: x\nCall log:\n  - y")], run_order=["r1", "r2"])
    md = render_markdown(a)
    assert "Call log" not in md
