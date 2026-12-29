"""Command-line interface.

Exit codes: 0 success / gate passed, 1 gate failed, 2 usage or parse error.
``runsense serve`` runs the upload UI until stopped.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .analysis import Analysis, analyze
from .baseline import Baseline, BaselineError
from .flaky import DEFAULT_FLIP_THRESHOLD, DEFAULT_QUARANTINE_SCORE, compute_flakiness, quarantine_list
from .gate import EXIT_USAGE, evaluate_gate
from .history import HistoryStore
from .llm import AnthropicSummarizer, LLMUnavailable
from .loader import load_runs
from .parsers import ParseError
from .report import render_html, render_json, render_markdown, write_report

DEFAULT_DB = ".runsense/history.db"


class UsageError(Exception):
    pass


def _add_inputs(p: argparse.ArgumentParser, required: bool = True) -> None:
    p.add_argument("--results", nargs="+", action="extend", required=required, metavar="PATH",
                   help="result files, directories or globs (JUnit XML, Playwright JSON, pytest-json-report, "
                        "Eggplant RunHistory.csv / LogFile.txt)")
    p.add_argument("--run-id", help="override the run id for every input file")
    p.add_argument("--commit", help="commit sha for the inputs (default: from file metadata)")
    p.add_argument("--branch", help="branch name for the inputs")
    p.add_argument("--config", help="config/environment label, e.g. linux-chrome")


def _add_analysis_opts(p: argparse.ArgumentParser) -> None:
    p.add_argument("--db", default=os.environ.get("RUNSENSE_DB"),
                   help="SQLite history store to compare against (env RUNSENSE_DB)")
    p.add_argument("--baseline", help="baseline JSON with known failures and quarantine")
    p.add_argument("--flip-threshold", type=float, default=DEFAULT_FLIP_THRESHOLD,
                   help=f"flip rate that marks a test flaky (default {DEFAULT_FLIP_THRESHOLD})")
    p.add_argument("--quarantine-score", type=float, default=DEFAULT_QUARANTINE_SCORE,
                   help=f"minimum flakiness score for the quarantine list (default {DEFAULT_QUARANTINE_SCORE})")


def _add_outputs(p: argparse.ArgumentParser) -> None:
    p.add_argument("--html", metavar="FILE", help="write the self-contained HTML report")
    p.add_argument("--json", metavar="FILE", help="write the JSON report")
    p.add_argument("--md", metavar="FILE", help="write the Markdown report (for a PR comment)")
    p.add_argument("--llm-summary", action="store_true",
                   help="add an LLM-written summary (needs ANTHROPIC_API_KEY and the 'anthropic' package)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="runsense", description="Test-failure triage for CI.")
    parser.add_argument("--version", action="version", version=f"runsense {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("analyze", help="cluster failures, find flaky tests, write reports")
    _add_inputs(p)
    _add_analysis_opts(p)
    _add_outputs(p)

    p = sub.add_parser("gate", help="CI gate: exit 1 when new failures exceed the limit")
    _add_inputs(p)
    _add_analysis_opts(p)
    _add_outputs(p)
    p.add_argument("--max-new-failures", type=int, default=0, help="allowed new failures (default 0)")
    p.add_argument("--ignore-flaky", action="store_true", help="flaky tests never block the gate")

    p = sub.add_parser("ingest", help="store runs in the local history database")
    _add_inputs(p)
    p.add_argument("--db", default=os.environ.get("RUNSENSE_DB") or DEFAULT_DB,
                   help=f"SQLite file (default {DEFAULT_DB}, env RUNSENSE_DB)")

    p = sub.add_parser("flaky", help="score flakiness and write a quarantine list")
    _add_inputs(p, required=False)
    p.add_argument("--db", default=os.environ.get("RUNSENSE_DB"), help="include runs from this history store")
    p.add_argument("--flip-threshold", type=float, default=DEFAULT_FLIP_THRESHOLD)
    p.add_argument("--min-score", type=float, default=DEFAULT_QUARANTINE_SCORE,
                   help=f"minimum score to quarantine (default {DEFAULT_QUARANTINE_SCORE})")
    p.add_argument("--output", help="quarantine list file: .json (details) or .txt (one test id per line)")

    p = sub.add_parser("baseline", help="write a baseline of currently failing tests")
    _add_inputs(p)
    p.add_argument("--output", required=True, help="baseline JSON file to write")
    p.add_argument("--db", default=os.environ.get("RUNSENSE_DB"), help="history store used for the quarantine list")
    p.add_argument("--with-quarantine", action="store_true",
                   help="also store the current quarantine list in the baseline")

    p = sub.add_parser("serve", help="upload UI: drop result files in a browser, get the HTML report")
    p.add_argument("--host", default="127.0.0.1", help="interface to listen on (default 127.0.0.1)")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT") or 8765),
                   help="port (default env PORT, else 8765)")
    return parser


def _load(args) -> list:
    return load_runs(args.results, run_id=args.run_id, commit=args.commit, branch=args.branch, config=args.config)


def _history(db: str | None, exclude: set[str]) -> list:
    if not db:
        return []
    with HistoryStore(db) as store:
        return store.runs(exclude=exclude)


def _run_analysis(args) -> tuple[Analysis, Baseline | None]:
    runs = _load(args)
    baseline = Baseline.load(args.baseline) if getattr(args, "baseline", None) else None
    history = _history(args.db, {r.run_id for r in runs})
    analysis = analyze(runs, history=history, baseline=baseline, flip_threshold=args.flip_threshold,
                       quarantine_score=args.quarantine_score)
    if getattr(args, "llm_summary", False):
        try:
            analysis.llm_summary = AnthropicSummarizer().summarize(analysis)
        except LLMUnavailable as exc:
            print(f"warning: {exc}", file=sys.stderr)
        except Exception as exc:  # network/API errors must not break CI triage
            print(f"warning: LLM summary failed: {type(exc).__name__}", file=sys.stderr)
    return analysis, baseline


def _write_outputs(args, analysis: Analysis, gate=None) -> None:
    if args.html:
        print(f"wrote {write_report(args.html, render_html(analysis, gate=gate))}")
    if args.json:
        print(f"wrote {write_report(args.json, render_json(analysis, gate=gate))}")
    if args.md:
        print(f"wrote {write_report(args.md, render_markdown(analysis, gate=gate))}")


def _print_summary(analysis: Analysis) -> None:
    s = analysis.summary
    print(f"runsense: {s['tests']} tests in {s['runs_analyzed']} run(s) (+{s['history_runs']} from history) | "
          f"passed {s['passed']}, failed {s['failed']}, errors {s['error']}, flaky {s['flaky']}, "
          f"skipped {s['skipped']} | pass rate {s['pass_rate'] * 100:.1f}%")
    print(f"{s['new_failures']} new failure(s), {s['known_failures']} known, {s['clusters']} clusters, "
          f"{s['flaky_tests']} flaky test(s)")
    for c in analysis.clusters[:10]:
        flag = "NEW " if c.is_new else "    "
        print(f"  {flag}[{c.impact:>3}] {c.category:<18} x{c.occurrences:<3} owner={c.suspected_owner:<7} {c.signature[:90]}")
    if analysis.llm_summary:
        print(f"summary: {analysis.llm_summary}")


def cmd_analyze(args) -> int:
    analysis, _ = _run_analysis(args)
    _print_summary(analysis)
    _write_outputs(args, analysis)
    return 0


def cmd_gate(args) -> int:
    if args.max_new_failures < 0:
        raise UsageError("--max-new-failures must be 0 or more")
    analysis, _ = _run_analysis(args)
    gate = evaluate_gate(analysis, max_new_failures=args.max_new_failures, ignore_flaky=args.ignore_flaky)
    _print_summary(analysis)
    for f in gate.blocking:
        print(f"  BLOCKING {f['test_id']}  [{f['category']}] {((f['message'] or '').splitlines() or [''])[0][:100]}")
    for f in gate.ignored:
        print(f"  ignored  {f['test_id']}  ({'quarantined' if f.get('quarantined') else 'flaky'})")
    print(gate.reason)
    _write_outputs(args, analysis, gate=gate)
    return gate.exit_code


def cmd_ingest(args) -> int:
    runs = _load(args)
    with HistoryStore(args.db) as store:
        store.add_runs(runs)
        total = store.count()
    print(f"ingested {len(runs)} run(s) into {args.db} ({total} run(s) stored)")
    return 0


def cmd_flaky(args) -> int:
    runs = _load(args) if args.results else []
    history = _history(args.db, {r.run_id for r in runs})
    if not runs and not history:
        raise UsageError("give --results and/or --db")
    infos = compute_flakiness(history + runs, flip_threshold=args.flip_threshold)
    q = quarantine_list(infos, min_score=args.min_score)
    flaky = sorted((i for i in infos.values() if i.is_flaky), key=lambda i: (-i.score, i.test_id))
    print(f"{len(flaky)} flaky test(s) across {len(history) + len(runs)} run(s); {len(q)} to quarantine")
    for i in flaky:
        print(f"  {i.score:.2f}  {i.history:<12} {i.test_id}  ({'; '.join(i.reasons)})")
    if args.output:
        out = Path(args.output)
        if out.suffix.lower() == ".txt":
            text = "".join(f"{i.test_id}\n" for i in q)
        else:
            text = json.dumps({"min_score": args.min_score, "quarantine": [i.to_dict() for i in q]}, indent=2) + "\n"
        print(f"wrote {write_report(out, text)}")
    return 0


def cmd_baseline(args) -> int:
    runs = _load(args)
    quarantine = []
    if args.with_quarantine:
        history = _history(args.db, {r.run_id for r in runs})
        quarantine = [i.test_id for i in quarantine_list(compute_flakiness(history + runs))]
    base = Baseline.from_runs(runs, quarantine=quarantine)
    base.save(args.output)
    print(f"wrote baseline with {len(base.known_failures)} known failure(s) and "
          f"{len(base.quarantine)} quarantined test(s) to {args.output}")
    return 0


def cmd_serve(args) -> int:
    from . import web  # stdlib only; imported here so other commands don't load it

    web.serve(args.host, args.port)
    return 0


COMMANDS = {"analyze": cmd_analyze, "gate": cmd_gate, "ingest": cmd_ingest, "flaky": cmd_flaky,
            "baseline": cmd_baseline, "serve": cmd_serve}


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except (ParseError, BaselineError, UsageError) as exc:
        print(f"runsense: error: {exc}", file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
