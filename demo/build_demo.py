"""Build the landing page from the sample report.

    python demo/build_demo.py                 (Windows: .venv\\Scripts\\python demo\\build_demo.py)

Reads examples/report.json and examples/report.md (regenerate them first if the analysis
changed, see TESTING.md) and writes demo/site/index.html with report.html beside it. The
site folder is static: upload it to any static host. Standard library only.
"""
from __future__ import annotations

import html
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXAMPLES = HERE.parent / "examples"
sys.path.insert(0, str(HERE.parent / "src"))
from runsense.report.markdown import CATEGORY_LABELS as LABELS  # noqa: E402


def e(value) -> str:
    return html.escape(str(value), quote=True)


def board_rows(d: dict, limit: int = 5) -> str:
    rows = []
    for c in d["clusters"][:limit]:
        if c["is_new"]:
            st, status, cls = "new", "New", "hot"
        elif c["flaky_members"] and set(c["flaky_members"]) >= set(c["test_ids"]):
            st, status, cls = "flaky", "Flaky", "flk"
        else:
            st, status, cls = "old", "Known", ""
        first = (c["sample_message"] or c["signature"]).splitlines()[0]
        subject = first if len(first) <= 70 else first[:69] + "…"
        rows.append(f'      <div class="row {cls}"><span class="n">{c["occurrences"]}</span>\n'
                    f'        <span class="what"><code>{e(subject)}</code><span class="kind">'
                    f'{e(LABELS.get(c["category"], c["category"]))}</span></span>\n'
                    f'        <span class="st {st}">{status}</span></div>')
    return "\n".join(rows)


def strip(d: dict) -> str:
    out = []
    for t in d["trends"]:
        bad = t["counts"]["failed"] + t["counts"]["error"]
        cells = "".join('<i class="f"></i>' for _ in range(min(bad, 8))) or "<i></i>"
        out.append(f'<div title="{e(t["run_id"])}: {bad} failing">{cells}<span>{e(t["run_id"])}</span></div>')
    return "".join(out)


def build(dst: Path = HERE / "site") -> Path:
    d = json.loads((EXAMPLES / "report.json").read_text(encoding="utf-8"))
    md = (EXAMPLES / "report.md").read_text(encoding="utf-8")
    s = d["summary"]
    latest = d["trends"][-1]
    gate = d.get("gate") or {}
    verdict = gate.get("reason") or f"{s['new_failures']} new failure(s), {s['known_failures']} known."
    page = (HERE / "landing.html").read_text(encoding="utf-8")
    values = {
        "__SAMPLE_LINE__": e(f"This demo uses synthetic results from Larkspur, a fictional shop: "
                             f"{s['runs_analyzed']} CI runs, {s['tests']} tests, {len(s['formats'])} result formats."),
        "__BOARD_HEADING__": e(f"{latest['run_id']} · {latest['pass_rate'] * 100:.0f}% passed"),
        "__VERDICT__": e(verdict),
        "__BOARD_ROWS__": board_rows(d),
        "__STRIP__": strip(d),
        "__PR_COMMENT__": e(md.strip()),
    }
    for key, value in values.items():
        page = page.replace(key, value)
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "index.html").write_text(page, encoding="utf-8", newline="\n")
    shutil.copyfile(EXAMPLES / "report.html", dst / "report.html")
    return dst / "index.html"


if __name__ == "__main__":
    print("wrote", build(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "site"))
