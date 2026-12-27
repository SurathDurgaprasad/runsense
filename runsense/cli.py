"""Command line: `runsense analyze RUN [RUN ...] --out DIR`.

Each RUN is a directory (all result files inside belong to one run) or a single file.
Runs are analysed in the order given, oldest first.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .analysis import analyse
from .model import TestResult
from .parsers import parse_file
from .report import render_html, render_json, render_markdown

RESULT_SUFFIXES = {".xml", ".json", ".txt"}


def load_runs(paths: list[str], warn=print) -> tuple[list[TestResult], list[str]]:
    results: list[TestResult] = []
    order: list[str] = []
    for raw in paths:
        p = Path(raw)
        run_id = p.name if p.is_dir() else p.stem
        files = sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in RESULT_SUFFIXES) if p.is_dir() else [p]
        got = 0
        for f in files:
            try:
                rs = parse_file(f, run_id=run_id)
            except ValueError as e:
                warn(f"skipped {f}: {e}")
                continue
            results.extend(rs)
            got += len(rs)
        if got:
            order.append(run_id)
        else:
            warn(f"no test results found in {p}")
    return results, order


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="runsense", description="Group test failures, flag flaky tests, suggest fixes.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    an = sub.add_parser("analyze", help="analyse one or more runs (oldest first)")
    an.add_argument("runs", nargs="+")
    an.add_argument("--out", default="runsense-report")
    an.add_argument("--title", default="Test failure analysis")
    an.add_argument("--ai", action="store_true", help="refine top causes with Claude (needs credentials and `pip install anthropic`)")
    an.add_argument("--fail-on-new", action="store_true", help="exit 3 if the latest run has new failures (CI gate)")
    web = sub.add_parser("serve", help="start the local upload UI")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=None, help="default: $PORT or 8765")
    sub.add_parser("mcp", help="run as an MCP server over stdio")
    args = ap.parse_args(argv)

    if args.cmd == "serve":
        import os
        from . import web as web_mod
        web_mod.serve(args.host, args.port or int(os.environ.get("PORT", "8765")))
        return 0
    if args.cmd == "mcp":
        from .mcp_server import run
        run()
        return 0

    results, order = load_runs(args.runs, warn=lambda m: print(m, file=sys.stderr))
    if not results:
        print("No test results could be read.", file=sys.stderr)
        return 2
    a = analyse(results, run_order=order)
    if args.ai:
        from .llm import enrich
        n = enrich(a)
        print(f"AI triage added to {n} causes" if n else "AI triage unavailable; using built-in rules", file=sys.stderr)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.html").write_text(render_html(a, args.title), encoding="utf-8")
    (out / "standup.md").write_text(render_markdown(a, args.title), encoding="utf-8")
    (out / "analysis.json").write_text(render_json(a), encoding="utf-8")
    print(render_markdown(a, args.title).splitlines()[0])
    print(f"Wrote {out / 'report.html'}, standup.md and analysis.json")
    if args.fail_on_new and a.new_failures:
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
