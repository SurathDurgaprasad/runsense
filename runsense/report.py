"""Render an Analysis as self-contained HTML, a Markdown standup note, or JSON."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from .analysis import Analysis
from .model import Status

_ENV = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"),
                   autoescape=select_autoescape(["html", "j2"]), trim_blocks=True, lstrip_blocks=True)


def to_dict(a: Analysis) -> dict:
    def totals(run):
        c = a.run_totals.get(run, {})
        return {s.value: c.get(s, 0) for s in Status}

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "runs": a.runs,
        "summary": {
            "runs": len(a.runs), "tests": a.total_tests, "latest_run": a.latest_run,
            "latest_pass_rate": a.latest_pass_rate, "latest_failures": a.latest_failures(),
            "clusters": len(a.clusters), "flaky": len(a.flaky),
            "new_failures": len(a.new_failures), "persistent": len(a.persistent),
            "incidents": len(a.incidents),
        },
        "run_totals": {run: totals(run) for run in a.runs},
        "clusters": [{
            "signature": c.signature, "headline": c.headline, "pattern": c.pattern,
            "error_type": c.error_type, "category": (c.ai or {}).get("category", c.diagnosis.category),
            "label": c.diagnosis.label,
            "likely_cause": (c.ai or {}).get("likely_cause", c.diagnosis.likely_cause),
            "suggested_fix": (c.ai or {}).get("suggested_fix", c.diagnosis.suggested_fix),
            "confidence": (c.ai or {}).get("confidence", c.diagnosis.confidence),
            "source": "ai" if c.ai else "rules",
            "tests": sorted(c.tests), "occurrences": c.occurrences, "runs": sorted(c.runs),
            "is_new": c.is_new, "is_incident": c.is_incident, "has_regression": c.has_regression, "flaky_tests": sorted(c.flaky_tests),
            "sample_test": c.sample_test, "sample_message": c.sample_message,
            "sample_trace": c.sample_trace[-4000:],
        } for c in a.clusters],
        "flaky": [vars(f) for f in a.flaky],
        "new_failures": [vars(t) for t in a.new_failures],
        "persistent": [vars(t) for t in a.persistent],
        "incidents": [vars(i) for i in a.incidents],
    }


def render_json(a: Analysis) -> str:
    return json.dumps(to_dict(a), indent=2)


def _plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def one_line(msg: str, limit: int = 140) -> str:
    """First line of an error, plus the locator line Playwright puts further down."""
    lines = [ln.strip() for ln in (msg or "").splitlines() if ln.strip()]
    if not lines:
        return ""
    text = lines[0]
    loc = next((ln for ln in lines[1:] if ln.startswith("Locator:")), "")
    if loc:
        text = f"{text} ({loc})"
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _verdict(d: dict) -> tuple[str, str]:
    s = d["summary"]
    if s["latest_failures"] == 0:
        return "good", "Green build. Nothing failed in the latest run."
    new_ids = {t["test_id"] for t in d["new_failures"]}
    if new_ids:
        causes = sum(1 for c in d["clusters"] if c["has_regression"])
        return "bad", f"{_plural(len(new_ids), 'test')} newly failing in {s['latest_run']}, from {_plural(causes, 'cause')}."
    if s["persistent"]:
        return "warn", f"Nothing new broke. {_plural(s['persistent'], 'test')} still failing from earlier runs."
    return "warn", "Nothing new broke. Every failure in the latest run is a known flaky test."


def render_html(a: Analysis, title: str = "Test failure analysis") -> str:
    d = to_dict(a)
    tone, verdict = _verdict(d)
    max_total = max((sum(v for k, v in t.items() if k != "skipped") for t in d["run_totals"].values()), default=1) or 1
    return _ENV.get_template("report.html.j2").render(d=d, one_line=one_line, title=title, tone=tone, verdict=verdict,
                                                      max_total=max_total)


def render_markdown(a: Analysis, title: str = "Test failure analysis") -> str:
    d = to_dict(a)
    s = d["summary"]
    _, verdict = _verdict(d)
    lines = [f"# {title}: {s['latest_pass_rate']}% pass rate in {s['latest_run']} ({s['latest_failures']} failing)",
             "", verdict, "",
             f"Across {s['runs']} runs and {s['tests']} tests: {s['clusters']} distinct failure causes, "
             f"{s['flaky']} flaky tests, {s['new_failures']} new failures, {s['persistent']} still failing.", ""]
    if d["incidents"]:
        lines += ["## Environment incidents", ""]
        lines += [f"- {i['run_id']}: {i['tests']} tests failed with {i['label'].lower()} (`{i['pattern'][:80]}`). Not counted as flaky."
                  for i in d["incidents"]] + [""]
    if d["new_failures"]:
        lines += ["## New failures", ""]
        lines += [f"- `{t['test_id']}`: {one_line(t['last_message'])}" for t in d["new_failures"]] + [""]
    if d["clusters"]:
        lines += ["## Top causes", ""]
        for c in d["clusters"][:5]:
            tag = " NEW" if c["is_new"] else (" (past outage)" if c["is_incident"] and d["summary"]["latest_run"] not in c["runs"] else "")
            lines.append(f"- **{c['headline']}**{tag}, {_plural(len(c['tests']), 'test')}: {c['suggested_fix']}")
        lines.append("")
    if d["flaky"]:
        lines += ["## Flaky", "", "History, oldest first: P pass, F fail, R passed on retry, ! outage, - skipped.", ""]
        lines += [f"- `{f['test_id']}` history `{f['history']}` (score {f['score']})" for f in d["flaky"][:10]] + [""]
    if d["persistent"]:
        lines += ["## Still failing", ""]
        lines += [f"- `{t['test_id']}` history `{t['history']}`: {one_line(t['last_message'])}" for t in d["persistent"]] + [""]
    return "\n".join(lines)
