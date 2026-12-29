"""MCP server (stdio) exposing runsense triage as tools.

Run:  runsense-mcp      or      python -m runsense.mcp_server

Tools read result files from local paths given by the client; nothing is
uploaded anywhere and no network calls are made.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from .analysis import Analysis, analyze
from .baseline import Baseline, BaselineError
from .categorize import categorize, next_steps, suspected_owner
from .flaky import DEFAULT_FLIP_THRESHOLD, DEFAULT_QUARANTINE_SCORE, compute_flakiness, quarantine_list
from .gate import evaluate_gate
from .history import HistoryStore
from .loader import load_runs
from .parsers import ParseError
from .model import Status, TestResult
from .report import render_markdown as _render_markdown
from .report.markdown import CATEGORY_LABELS
from .signature import signature_for

app = MCPServer(
    "runsense",
    instructions=(
        "Test-failure triage for CI results. Pass local paths, directories or globs of JUnit XML, "
        "Playwright JSON, pytest-json-report or Eggplant RunHistory.csv/LogFile.txt files. "
        "Optionally pass a baseline JSON and a SQLite history db created with `runsense ingest`."
    ),
)


@contextmanager
def _expected_errors() -> Iterator[None]:
    """Report bad input (paths, baselines, arguments) to the client as a readable tool error."""
    try:
        yield
    except (ParseError, BaselineError, ValueError) as exc:
        raise ToolError(str(exc)) from exc


def _analysis(paths: list[str], baseline: str | None, db: str | None,
              flip_threshold: float = DEFAULT_FLIP_THRESHOLD) -> Analysis:
    runs = load_runs(paths)
    history = []
    if db:
        with HistoryStore(db) as store:
            history = store.runs(exclude={r.run_id for r in runs})
    base = Baseline.load(baseline) if baseline else None
    return analyze(runs, history=history, baseline=base, flip_threshold=flip_threshold)


def _cluster_brief(c, include_stack: bool = False) -> dict:
    d = {
        "id": c.id, "category": c.category, "signature": c.signature, "impact": c.impact,
        "occurrences": c.occurrences, "runs_affected": c.runs_affected, "is_new": c.is_new,
        "suspected_owner": c.suspected_owner, "test_ids": c.test_ids, "next_steps": c.next_steps,
        "sample_message": (c.sample_message or "")[:500], "flaky_members": c.flaky_members,
    }
    if include_stack:
        d["sample_stack"] = (c.sample_stack or "")[:2000]
    return d


@app.tool()
def analyze_results(paths: list[str], baseline: str | None = None, db: str | None = None,
                    flip_threshold: float = DEFAULT_FLIP_THRESHOLD) -> dict:
    """Analyse test results: summary counts, top failure clusters, new vs known failures, flaky count."""
    with _expected_errors():
        a = _analysis(paths, baseline, db, flip_threshold)
        return {
            "summary": a.summary,
            "top_clusters": [_cluster_brief(c) for c in a.clusters[:5]],
            "new_failures": [{k: f[k] for k in ("test_id", "category", "message", "is_flaky")} for f in a.new_failures],
            "known_failures": [f["test_id"] for f in a.known_failures],
            "flaky_tests": [f.test_id for f in a.flaky],
        }


@app.tool()
def list_clusters(paths: list[str], limit: int = 20, category: str | None = None,
                  baseline: str | None = None, db: str | None = None) -> dict:
    """List failure clusters ranked by impact, optionally filtered by category
    (assertion, timeout, element_not_found, network, environment_config, infra_oom, setup_teardown, unknown)."""
    with _expected_errors():
        a = _analysis(paths, baseline, db)
        clusters = [c for c in a.clusters if category is None or c.category == category]
        return {"clusters": [_cluster_brief(c, include_stack=True) for c in clusters[: max(limit, 0)]]}


@app.tool()
def get_flaky_tests(paths: list[str] | None = None, db: str | None = None,
                    min_score: float = DEFAULT_QUARANTINE_SCORE,
                    flip_threshold: float = DEFAULT_FLIP_THRESHOLD) -> dict:
    """Flakiness scores across runs (from result paths and/or a history db) and the quarantine list."""
    with _expected_errors():
        runs = load_runs(paths) if paths else []
        history = []
        if db:
            with HistoryStore(db) as store:
                history = store.runs(exclude={r.run_id for r in runs})
        if not runs and not history:
            raise ValueError("give paths and/or db")
        infos = compute_flakiness(history + runs, flip_threshold=flip_threshold)
        flaky = sorted((i for i in infos.values() if i.is_flaky), key=lambda i: (-i.score, i.test_id))
        return {
            "runs": len(runs) + len(history),
            "flaky": [i.to_dict() for i in flaky],
            "quarantine": [i.test_id for i in quarantine_list(infos, min_score=min_score)],
        }


@app.tool()
def gate_check(paths: list[str], max_new_failures: int = 0, ignore_flaky: bool = False,
               baseline: str | None = None, db: str | None = None) -> dict:
    """Evaluate the CI gate: passed is false (exit_code 1) when new failures exceed max_new_failures."""
    with _expected_errors():
        if max_new_failures < 0:
            raise ValueError("max_new_failures must be 0 or more")
        a = _analysis(paths, baseline, db)
        return evaluate_gate(a, max_new_failures=max_new_failures, ignore_flaky=ignore_flaky).to_dict()


@app.tool()
def render_markdown(paths: list[str], baseline: str | None = None, db: str | None = None,
                    max_new_failures: int | None = None, ignore_flaky: bool = False) -> dict:
    """Markdown triage report suitable for a pull-request comment (returned, never posted)."""
    with _expected_errors():
        a = _analysis(paths, baseline, db)
        gate = (evaluate_gate(a, max_new_failures=max_new_failures, ignore_flaky=ignore_flaky)
                if max_new_failures is not None else None)
        return {"markdown": _render_markdown(a, gate=gate)}


@app.tool()
def explain_failure(message: str, stack_trace: str | None = None) -> dict:
    """Classify one failure message (and optional stack trace): signature, category, likely owner, next steps."""
    with _expected_errors():
        if not (message or "").strip() and not (stack_trace or "").strip():
            raise ValueError("give a failure message or a stack trace")
        r = TestResult(suite="", test_id="", name="", status=Status.FAILED, message=message, stack_trace=stack_trace)
        cat = categorize(r)
        return {"signature": signature_for(message, stack_trace), "category": cat.value,
                "label": CATEGORY_LABELS.get(cat.value, cat.value),
                "suspected_owner": suspected_owner(cat, r), "next_steps": next_steps(cat)}


def main() -> None:
    app.run("stdio")


if __name__ == "__main__":
    main()
