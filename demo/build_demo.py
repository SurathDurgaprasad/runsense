"""Build the demo landing page from a RunSense analysis.

  python demo/build_demo.py samples/report demo/site
Writes demo/site/index.html and copies report.html beside it.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

HERE = Path(__file__).parent


def board_rows(d: dict, limit: int = 5) -> list[dict]:
    latest = d["summary"]["latest_run"]
    rows = []
    for c in d["clusters"]:
        if latest not in c["runs"]:
            continue
        n_latest = len(c["tests"]) if c["is_new"] else None
        if c["is_new"]:
            st, status, cls = "new", "New", "hot"
        elif c["has_regression"]:
            st, status, cls = "reg", "Regression", "hot"
        elif set(c["tests"]) <= set(c["flaky_tests"]):
            st, status, cls = "flaky", "Flaky", "flk"
        else:
            st, status, cls = "old", "Still failing", ""
        subject = c["headline"].split(": ", 1)[1] if ": " in c["headline"] else ""
        rows.append({"n": n_latest or len(c["tests"]), "subject": subject, "label": c["label"],
                     "kind": c["label"], "st": st, "status": status, "cls": cls})
    order = {"new": 0, "reg": 1, "old": 2, "flaky": 3}
    rows.sort(key=lambda r: order[r["st"]])
    return rows[:limit]


def strip(d: dict) -> list[dict]:
    out = []
    for run in d["runs"]:
        cells = []
        for c in d["clusters"][:8]:
            if run in c["runs"]:
                cells.append("x" if c["is_incident"] and not set(c["runs"]) - {run} else "f")
        t = d["run_totals"][run]
        out.append({"run": run, "label": run.split("-", 1)[-1].replace("-", "/"), "bad": t["failed"] + t["error"],
                    "cells": cells or [""]})
    return out


def main(src: str, dst: str):
    src_p, dst_p = Path(src), Path(dst)
    d = json.loads((src_p / "analysis.json").read_text())
    md = (src_p / "standup.md").read_text()
    verdict = md.splitlines()[2]
    env = Environment(loader=FileSystemLoader(HERE), autoescape=select_autoescape(["html", "j2"]))
    html = env.get_template("landing.html.j2").render(s=d["summary"], verdict=verdict, board=board_rows(d),
                                                       strip=strip(d), standup=md.strip())
    dst_p.mkdir(parents=True, exist_ok=True)
    (dst_p / "index.html").write_text(html, encoding="utf-8")
    shutil.copy(src_p / "report.html", dst_p / "report.html")
    print(f"Wrote {dst_p / 'index.html'}")


if __name__ == "__main__":
    main(*(sys.argv[1:3] if len(sys.argv) > 2 else ("samples/report", "demo/site")))
