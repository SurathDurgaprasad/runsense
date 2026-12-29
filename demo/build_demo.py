"""Build the landing page from the sample report.

    python demo/build_demo.py                 (Windows: .venv\\Scripts\\python demo\\build_demo.py)

Reads examples/report.json and examples/report.md (regenerate them first if the analysis
changed, see TESTING.md) and writes demo/site/: index.html, the sample report.html, and
upload.html with its scripts in static/ (the same page `runsense serve` shows). The site
folder is static: the GitHub Pages workflow publishes it. Set apiBase in
demo/site/static/config.js (or in src/runsense/static/config.js before building) to point
the upload page at your own RunSense server, for example a free Render web service.
Standard library only.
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
from runsense.report.html import SIGNALS, signal_of  # noqa: E402
from runsense.report.markdown import CATEGORY_LABELS as LABELS  # noqa: E402

STATIC = HERE.parent / "src" / "runsense" / "static"


def e(value) -> str:
    return html.escape(str(value), quote=True)


TRACKS = SIGNALS  # (key, word, what to do), the same signals as the HTML report


def track_of(c: dict) -> str:
    return signal_of(c["category"], c["is_new"], c["flaky_members"], c["test_ids"])


def subject(c: dict, limit: int = 70) -> str:
    first = (c["sample_message"] or c["signature"]).splitlines()[0]
    return first if len(first) <= limit else first[:limit - 1] + "…"


def board_rows(d: dict, limit: int = 5) -> str:
    """One track per signal: a well the latest run's dots sort into, and the top causes (by impact) on it."""
    top = {c["id"] for c in d["clusters"][:limit]}
    out = []
    for t, word, verdict in TRACKS:
        cs = [c for c in d["clusters"] if track_of(c) == t]
        if not cs:
            continue
        n = sum(c["occurrences"] for c in cs)
        rows = []
        for c in cs:
            if c["id"] not in top:
                continue
            badge = '<span class="badge">New</span>' if c["is_new"] else ""
            rows.append(f'<li class="row t-{t}"><a href="report.html#cluster-{e(c["id"])}"><code>{e(subject(c))}</code>'
                        f'<span class="n" aria-label="{c["occurrences"]} failing">{c["occurrences"]}</span>'
                        f'<span class="act">{e(LABELS.get(c["category"], c["category"]))}, likely owner: '
                        f'{e(c["suspected_owner"])}{badge}</span></a></li>')
        rest = len(cs) - len(rows)
        more = (f'<p class="more">{rest} {"more cause" if rest == 1 else "more causes"} in the sample report</p>'
                if rest else "")
        ul = f'<ul class="causes">{"".join(rows)}</ul>' if rows else ""
        out.append(f'      <section class="track t-{t}" aria-labelledby="tr-{t}"><div class="th"><span class="head" '
                   f'aria-hidden="true"><i></i></span><h3 id="tr-{t}">{word} {n}<span>{verdict}</span></h3></div>'
                   f'<div><div class="well t-{t}" id="w-{t}"></div>{ul}{more}</div></section>')
    return "\n".join(out)


def nights(d: dict) -> tuple[str, str]:
    """Columns of failing-test marks per run, oldest first. The latest run's marks are the dots that sort."""
    latest = d["trends"][-1]["run_id"]
    dots = [track_of(c) for t, _, _ in TRACKS for c in d["clusters"] if track_of(c) == t for _ in range(c["occurrences"])]
    cols, labels = [], []
    for r in d["trends"]:
        bad = r["counts"]["failed"] + r["counts"]["error"]
        if r["run_id"] == latest:
            cells = "".join(f'<span class="cell"><i class="dot" data-t="{t}"></i></span>' for t in dots)
            cells += '<span class="cell"></span>' * max(bad - len(dots), 0)
        else:
            cells = '<span class="cell past"></span>' * bad
        cols.append(f'<div class="night"><div class="cells">{cells}</div></div>')
        labels.append(f'<span{" class=\"last\"" if r["run_id"] == latest else ""}><b>{bad}</b>{e(r["run_id"])}</span>')
    return "".join(cols), "".join(labels)


def build(dst: Path = HERE / "site") -> Path:
    d = json.loads((EXAMPLES / "report.json").read_text(encoding="utf-8"))
    md = (EXAMPLES / "report.md").read_text(encoding="utf-8")
    s = d["summary"]
    latest = d["trends"][-1]
    gate = d.get("gate") or {}
    verdict = gate.get("reason") or f"{s['new_failures']} new failure(s), {s['known_failures']} known."
    page = (HERE / "landing.html").read_text(encoding="utf-8")
    cols, labels = nights(d)
    bad = latest["counts"]["failed"] + latest["counts"]["error"]
    per_track = [(word.lower(), sum(1 for c in d["clusters"] if track_of(c) == t)) for t, word, _ in TRACKS]
    values = {
        "__SAMPLE_LINE__": e(f"This demo uses synthetic results from Larkspur, a fictional shop: "
                             f"{s['runs_analyzed']} CI runs, {s['tests']} tests, {len(s['formats'])} result formats."),
        "__BOARD_HEADING__": e(f"Sample: {latest['run_id']}, {latest['pass_rate'] * 100:.0f}% passed"),
        "__VERDICT__": e(verdict),
        "__BOARD_ROWS__": board_rows(d),
        "__NIGHTS__": cols,
        "__NIGHT_LABELS__": labels,
        "__NIGHTS_LABEL__": e("Failing tests per run, oldest first: "
                              + ", ".join(f"{r['run_id']} {r['counts']['failed'] + r['counts']['error']}"
                                          for r in d["trends"])),
        "__NIGHT_TEXT__": e(f"Showing failing tests per run, all red, the way CI shows them. "
                            f"{latest['run_id']} has {bad} failing."),
        "__CAUSE_TEXT__": e(f"Sorted the {bad} failing tests of {latest['run_id']} into {len(d['clusters'])} causes: "
                            + ", ".join(f"{n} {w}" for w, n in per_track if n) + "."),
        "__BOARD_NOTE__": e(f"Numbers are failing tests in {latest['run_id']}. A New tag marks a cause the gate "
                            f"counts as new, on any track."),
        "__PR_COMMENT__": e(md.strip()),
    }
    for key, value in values.items():
        page = page.replace(key, value)
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "index.html").write_text(page, encoding="utf-8", newline="\n")
    shutil.copyfile(EXAMPLES / "report.html", dst / "report.html")
    upload = (STATIC / "upload.html").read_text(encoding="utf-8")
    upload = (upload.replace('data-mode="server"', 'data-mode="static"', 1)
                    .replace('<a class="mark" href="https://github.com/SurathDurgaprasad/runsense">',
                             '<a class="mark" href="index.html">', 1)
                    .replace("{msg}", "").replace("{mb}", "20"))
    (dst / "upload.html").write_text(upload, encoding="utf-8", newline="\n")
    (dst / "static").mkdir(exist_ok=True)
    for name in ("config.js", "byok.js", "upload.js"):
        shutil.copyfile(STATIC / name, dst / "static" / name)
    return dst / "index.html"


if __name__ == "__main__":
    print("wrote", build(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "site"))
