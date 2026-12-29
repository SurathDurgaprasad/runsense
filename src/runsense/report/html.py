"""Single-file HTML report. No external fonts, scripts or images.

Design: a triage board. Colours follow the START triage tags used in emergency
medicine: red = blocking (new failure), amber = flaky, green = passing, on a
cool slate "clipboard" base. Failure clusters are rendered as tags on a rack;
everything else is kept to plain, quiet tables.
"""

from __future__ import annotations

from html import escape

from ..analysis import Analysis
from .markdown import CATEGORY_LABELS

CSS = """
:root{
  --base:#e9edf1; --sheet:#f7f9fb; --ink:#1c2430; --muted:#566170; --rule:#c9d1da;
  --red:#c8323c; --red-soft:#f6dfe0; --amber:#c98a10; --amber-soft:#f8ebcc;
  --green:#2f8f5b; --green-soft:#d9eee2; --slate:#7d8896; --skip:#aab3be;
  --display:"Bahnschrift","DIN Alternate","Roboto Condensed","Arial Narrow",sans-serif;
  --body:"Segoe UI",system-ui,-apple-system,"Helvetica Neue",Arial,sans-serif;
  --code:"Cascadia Code","Cascadia Mono",Consolas,"SFMono-Regular",Menlo,monospace;
}
*{box-sizing:border-box}
html{background:var(--base);color:var(--ink);font:16px/1.55 var(--body)}
body{margin:0}
a{color:inherit}
:focus-visible{outline:3px solid var(--ink);outline-offset:2px}
.wrap{max-width:1120px;margin:0 auto;padding:28px 24px 64px}
header.top{display:flex;flex-wrap:wrap;gap:8px 24px;align-items:baseline;justify-content:space-between;
  border-bottom:2px solid var(--ink);padding-bottom:10px}
.mark{font:600 20px/1 var(--display);letter-spacing:.02em}
.mark b{display:inline-block;width:12px;height:12px;border-radius:50%;background:var(--ink);margin-right:8px;
  box-shadow:16px 0 0 var(--red),32px 0 0 var(--amber),48px 0 0 var(--green);margin-right:60px;vertical-align:-1px}
.meta{color:var(--muted);font-size:14px;display:flex;flex-wrap:wrap;gap:4px 18px}
.meta code{font:13px var(--code);color:var(--ink)}
nav.jump{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:14px;margin:12px 0 0}
nav.jump a{color:var(--muted);text-decoration:none;border-bottom:1px solid var(--rule)}
nav.jump a:hover{color:var(--ink);border-color:var(--ink)}
.verdict{margin:40px 0 8px;font:600 clamp(34px,6vw,68px)/1.02 var(--display);letter-spacing:-.01em;max-width:18ch}
.verdict.block{color:var(--red)} .verdict.warn{color:#8a5d00} .verdict.ok{color:var(--green)}
.lede{max-width:68ch;color:var(--muted);margin:0 0 28px;font-size:17px}
section{margin-top:56px}
h2{font:600 28px/1.15 var(--display);margin:0 0 6px}
.sub{color:var(--muted);margin:0 0 20px;max-width:72ch}
/* summary: one proportional strip */
.strip{display:flex;height:22px;border-radius:3px;overflow:hidden;background:var(--rule)}
.strip span{display:block;height:100%}
.legend{display:flex;flex-wrap:wrap;gap:6px 22px;margin:12px 0 0;padding:0;list-style:none;font-size:15px}
.legend li{display:flex;align-items:center;gap:8px}
.legend i{width:12px;height:12px;border-radius:2px;display:inline-block}
.legend strong{font:600 20px/1 var(--display)}
.c-pass{background:var(--green)} .c-flaky{background:var(--amber)} .c-fail{background:var(--red)}
.c-error{background:#7a1d24} .c-skip{background:var(--skip)}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:0;margin-top:22px;
  border-top:1px solid var(--rule)}
.facts div{padding:12px 16px 12px 0;border-bottom:1px solid var(--rule)}
.facts dt{color:var(--muted);font-size:14px} .facts dd{margin:0;font:600 24px/1.2 var(--display)}
/* cluster rack: triage tags */
.rack{display:grid;gap:14px}
details.tag{position:relative;background:var(--sheet);border:1px solid var(--rule);border-left:14px solid var(--slate);
  border-radius:4px 14px 14px 4px;padding:0}
details.tag.new{border-left-color:var(--red)}
details.tag.flaky{border-left-color:var(--amber)}
details.tag>summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:1fr auto;gap:4px 20px;
  padding:16px 22px 16px 46px;position:relative}
details.tag>summary::-webkit-details-marker{display:none}
details.tag>summary::before{content:"";position:absolute;left:16px;top:21px;width:14px;height:14px;border-radius:50%;
  background:var(--base);border:2px solid var(--rule)}
details.tag[open]>summary{border-bottom:1px dashed var(--rule)}
.tag-title{font:600 19px/1.25 var(--display)}
.tag-title small{font:500 14px var(--body);color:var(--muted);margin-left:10px}
.sig{grid-column:1/-1;font:13.5px/1.45 var(--code);color:var(--ink);word-break:break-word}
.impact{text-align:right;font:600 30px/1 var(--display)}
.impact span{display:block;font:400 12px var(--body);color:var(--muted)}
.badges{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:6px}
.badge{font-size:13px;padding:1px 9px;border-radius:999px;background:var(--base);color:var(--ink)}
.badge.new{background:var(--red-soft);color:#8f1d25} .badge.flaky{background:var(--amber-soft);color:#6b4700}
.tag-body{padding:16px 22px 20px 46px;display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:22px}
.tag-body h3{font:600 15px var(--body);margin:0 0 6px}
.tag-body ul{margin:0;padding-left:18px}
.tag-body li{margin:2px 0}
pre{font:12.5px/1.5 var(--code);background:#eef1f5;border:1px solid var(--rule);padding:10px 12px;border-radius:4px;
  overflow:auto;max-height:260px;white-space:pre-wrap;word-break:break-word;margin:0 0 14px}
.tests li code{font:13px var(--code);word-break:break-all}
.att{font-size:13px;color:var(--muted)}
/* tables */
.two{display:grid;grid-template-columns:1fr 1fr;gap:28px}
table{width:100%;border-collapse:collapse;font-size:14.5px}
caption{text-align:left;font:600 18px var(--display);padding-bottom:8px}
th{text-align:left;font-weight:600;color:var(--muted);border-bottom:2px solid var(--ink);padding:6px 10px 6px 0}
td{border-bottom:1px solid var(--rule);padding:8px 10px 8px 0;vertical-align:top}
td code{font:13px var(--code);word-break:break-word}
td .msg{color:var(--muted);font-size:13.5px;display:block;margin-top:2px;word-break:break-word}
.num{text-align:right;font-variant-numeric:tabular-nums}
.score{display:flex;align-items:center;gap:8px}
.score i{display:block;height:8px;border-radius:4px;background:var(--amber);min-width:3px}
.hist{display:flex;gap:3px}
.hist i{width:11px;height:16px;border-radius:2px;display:block}
.hist .P{background:var(--green)} .hist .F{background:var(--red)} .hist .K{background:var(--amber)}
.hist .S{background:var(--skip)}
.empty{padding:18px 20px;background:var(--green-soft);border-radius:4px;color:#1d5c3a;max-width:60ch}
/* trend */
figure{margin:0}
.chart{background:var(--sheet);border:1px solid var(--rule);border-radius:4px;padding:14px 10px 6px}
.chart svg{display:block;width:100%;height:auto}
.chart text{font-family:var(--body);fill:var(--muted)}
figcaption{color:var(--muted);font-size:14px;margin-top:8px}
details.plain{margin-top:12px} details.plain summary{cursor:pointer;color:var(--muted)}
footer{margin-top:64px;padding-top:14px;border-top:1px solid var(--rule);color:var(--muted);font-size:14px;max-width:80ch}
@media (max-width:820px){.two,.tag-body{grid-template-columns:1fr}.tag-body,details.tag>summary{padding-left:40px}}
@media (prefers-reduced-motion:no-preference){details.tag[open] .tag-body{animation:drop .18s ease-out}}
@keyframes drop{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}
@media print{details.tag .tag-body{display:grid}html{background:#fff}}
"""


def e(value: object) -> str:
    return escape("" if value is None else str(value), quote=True)


def _cat(c: str) -> str:
    return CATEGORY_LABELS.get(c, c)


def _verdict(analysis: Analysis, gate) -> tuple[str, str, str]:
    s = analysis.summary
    n_new = s["new_failures"]
    if gate is not None:
        n_block = len(gate.blocking)
        if not gate.passed:
            head = f"{n_block} new failure{'s' if n_block != 1 else ''} block this build"
            return "block", head, gate.reason + "."
        return ("ok" if not analysis.flaky else "warn",
                "Gate passed", gate.reason + ".")
    if n_new:
        head = f"{n_new} new failure{'s' if n_new != 1 else ''} to triage"
        return "block", head, "New means not in the baseline and not failing in earlier runs."
    if s["known_failures"]:
        return "warn", "Only known failures", "Everything failing has failed before or is in the baseline."
    return "ok", "No failures", "Every executed test passed."


def _summary(analysis: Analysis) -> str:
    s = analysis.summary
    total = max(s["tests"], 1)
    parts = [("c-pass", "Passed", s["passed"]), ("c-flaky", "Passed on retry", s["flaky"]),
             ("c-fail", "Failed", s["failed"]), ("c-error", "Errored", s["error"]),
             ("c-skip", "Skipped", s["skipped"])]
    strip = "".join(f'<span class="{cls}" style="width:{n / total * 100:.3f}%" title="{e(label)}: {n}"></span>'
                    for cls, label, n in parts if n)
    legend = "".join(f'<li><i class="{cls}"></i><strong>{n}</strong> {e(label)}</li>' for cls, label, n in parts)
    facts = [("Pass rate", f"{s['pass_rate'] * 100:.1f}%"), ("New failures", s["new_failures"]),
             ("Known failures", s["known_failures"]), ("Clusters", s["clusters"]),
             ("Flaky tests", s["flaky_tests"]), ("Runs analysed", s["runs_analyzed"] + s["history_runs"])]
    dl = "".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in facts)
    return (f'<div class="strip" role="img" aria-label="Result mix of {s["tests"]} tests">{strip}</div>'
            f'<ul class="legend">{legend}</ul><dl class="facts">{dl}</dl>')


def _clusters(analysis: Analysis) -> str:
    if not analysis.clusters:
        return '<p class="empty">No failures in the latest results, so there is nothing to cluster.</p>'
    out = ['<div class="rack">']
    for i, c in enumerate(analysis.clusters):
        cls = "new" if c.is_new else ("flaky" if c.flaky_members and len(c.flaky_members) == c.occurrences else "")
        badges = [f'<span class="badge">{c.occurrences} test{"s" if c.occurrences != 1 else ""}</span>',
                  f'<span class="badge">seen in {c.runs_affected} run{"s" if c.runs_affected != 1 else ""}</span>',
                  f'<span class="badge">likely owner: {e(c.suspected_owner)}</span>']
        if c.is_new:
            badges.insert(0, '<span class="badge new">new</span>')
        if c.flaky_members:
            badges.append(f'<span class="badge flaky">{len(c.flaky_members)} flaky</span>')
        badges += [f'<span class="badge">{e(f)}</span>' for f in c.formats]
        tests = "".join(
            f'<li><code>{e(t["test_id"])}</code>{" (new)" if t["is_new"] else ""}{" (flaky)" if t["is_flaky"] else ""}'
            + (f'<div class="att">Attachments: {", ".join(e(a) for a in t["attachments"])}</div>' if t["attachments"] else "")
            + "</li>" for t in c.tests)
        steps = "".join(f"<li>{e(s)}</li>" for s in c.next_steps)
        stack = f"<h3>Stack trace</h3><pre>{e(c.sample_stack)}</pre>" if c.sample_stack else ""
        out.append(
            f'<details class="tag {cls}" id="cluster-{e(c.id)}"{" open" if i == 0 else ""}>'
            f'<summary><div class="tag-title">{e(_cat(c.category))}<small>cluster {e(c.id)}</small></div>'
            f'<div class="impact">{c.impact}<span>impact</span></div>'
            f'<div class="sig">{e(c.signature)}</div><div class="badges">{"".join(badges)}</div></summary>'
            f'<div class="tag-body"><div><h3>Example message</h3><pre>{e(c.sample_message)}</pre>{stack}</div>'
            f'<div><h3>Affected tests</h3><ul class="tests">{tests}</ul>'
            f'<h3 style="margin-top:14px">Next steps</h3><ul>{steps}</ul></div></div></details>')
    out.append("</div>")
    return "".join(out)


def _failure_table(rows: list[dict], caption: str, empty: str) -> str:
    if not rows:
        return f"<div><table><caption>{e(caption)} (0)</caption></table><p class='sub'>{e(empty)}</p></div>"
    body = "".join(
        f'<tr><td><code>{e(r["name"])}</code><span class="msg">{e(r["suite"])}</span>'
        f'<span class="msg">{e((r["message"] or "")[:220])}</span></td>'
        f'<td>{e(_cat(r["category"]))}{"<br><span class=msg>flaky</span>" if r["is_flaky"] else ""}</td>'
        f'<td><a href="#cluster-{e(r["cluster_id"])}">{e(r["cluster_id"])}</a></td></tr>' for r in rows)
    return (f'<div><table><caption>{e(caption)} ({len(rows)})</caption>'
            f"<thead><tr><th>Test</th><th>Category</th><th>Cluster</th></tr></thead><tbody>{body}</tbody></table></div>")


def _flaky(analysis: Analysis) -> str:
    if not analysis.flaky:
        return '<p class="empty">No flaky tests detected across the analysed runs.</p>'
    rows = []
    for f in analysis.flaky:
        hist = "".join(f'<i class="{ch}" title="{ {"P": "pass", "F": "fail", "K": "passed on retry", "S": "skipped"}[ch]}"></i>'
                       for ch in f.history[-20:])
        rows.append(
            f'<tr><td><div class="score"><i style="width:{max(f.score, .03) * 60:.0f}px"></i>{f.score:.2f}</div></td>'
            f'<td><code>{e(f.name)}</code><span class="msg">{e(f.suite)}</span></td>'
            f'<td><div class="hist" aria-label="history {e(f.history)}">{hist}</div></td>'
            f'<td>{e("; ".join(f.reasons))}</td></tr>')
    quarantine = "\n".join(q.test_id for q in analysis.quarantine)
    return ('<table><thead><tr><th>Score</th><th>Test</th><th>History, oldest first</th><th>Why it is flaky</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table>'
            '<p class="sub" style="margin-top:10px">Green passed, red failed, amber passed only after a retry, grey skipped.</p>'
            f'<details class="plain"><summary>Quarantine list ({len(analysis.quarantine)} tests)</summary>'
            f"<pre>{e(quarantine) or 'Empty'}</pre></details>")


def _trend(analysis: Analysis) -> str:
    runs = analysis.trends
    if not runs:
        return "<p class='sub'>No runs.</p>"
    w, h, pad_l, pad_b, top = 1000, 280, 40, 46, 14
    n = len(runs)
    slot = (w - pad_l) / n
    bar = min(56, slot * 0.62)
    peak = max(r["counts"]["total"] for r in runs) or 1
    scale = (h - pad_b - top) / peak
    parts = [f'<svg viewBox="0 0 {w} {h}" role="img" aria-labelledby="trend-title">'
             f'<title id="trend-title">Results per run, oldest to newest</title>']
    for frac in (0, .5, 1):
        y = h - pad_b - peak * frac * scale
        parts.append(f'<line x1="{pad_l}" x2="{w}" y1="{y:.1f}" y2="{y:.1f}" stroke="#c9d1da" stroke-width="1"/>'
                     f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="12">{round(peak * frac)}</text>')
    colors = [("passed", "#2f8f5b"), ("flaky", "#c98a10"), ("failed", "#c8323c"), ("error", "#7a1d24"),
              ("skipped", "#aab3be")]
    for i, r in enumerate(runs):
        x = pad_l + i * slot + (slot - bar) / 2
        y = h - pad_b
        for key, color in colors:
            v = r["counts"].get(key, 0)
            if not v:
                continue
            hh = v * scale
            y -= hh
            parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar:.1f}" height="{hh:.1f}" fill="{color}">'
                         f'<title>{e(r["run_id"])}: {v} {key}</title></rect>')
        cx = x + bar / 2
        parts.append(f'<text x="{cx:.1f}" y="{h - pad_b + 18}" text-anchor="middle" font-size="12.5"'
                     f'{" font-weight=\"600\" style=\"fill:#1c2430\"" if r.get("is_input") and i == n - 1 else ""}>{e(r["run_id"])}</text>'
                     f'<text x="{cx:.1f}" y="{h - pad_b + 34}" text-anchor="middle" font-size="11.5">'
                     f'{r["pass_rate"] * 100:.0f}% pass</text>')
    parts.append("</svg>")
    table_rows = "".join(
        f'<tr><td>{e(r["run_id"])}</td><td>{e((r["timestamp"] or "")[:16].replace("T", " "))}</td>'
        f'<td><code>{e(r["commit"] or "")}</code></td><td class="num">{r["counts"]["passed"]}</td>'
        f'<td class="num">{r["counts"]["flaky"]}</td><td class="num">{r["counts"]["failed"] + r["counts"]["error"]}</td>'
        f'<td class="num">{r["counts"]["skipped"]}</td><td class="num">{r["pass_rate"] * 100:.1f}%</td></tr>'
        for r in runs)
    return (f'<figure class="chart">{"".join(parts)}</figure>'
            '<figcaption>Stacked results per run: passed, passed on retry, failed, errored, skipped.</figcaption>'
            '<details class="plain"><summary>Show the numbers</summary><table><thead><tr><th>Run</th><th>Started (UTC)</th>'
            '<th>Commit</th><th class="num">Passed</th><th class="num">On retry</th><th class="num">Failed</th>'
            f'<th class="num">Skipped</th><th class="num">Pass rate</th></tr></thead><tbody>{table_rows}</tbody></table></details>')


def render_html(analysis: Analysis, gate=None, title: str = "runsense test triage") -> str:
    s = analysis.summary
    tone, headline, lede = _verdict(analysis, gate)
    run_ids = [r["run_id"] for r in analysis.runs]
    runs_label = run_ids[0] if len(run_ids) == 1 else f"{run_ids[0]} to {run_ids[-1]} ({len(run_ids)} runs)"
    commit = f'<span>Commit <code>{e(s["latest_commit"])}</code></span>' if s.get("latest_commit") else ""
    llm = f'<p class="lede"><strong>Summary:</strong> {e(analysis.llm_summary)}</p>' if analysis.llm_summary else ""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<header class="top">
  <div class="mark"><b aria-hidden="true"></b>runsense</div>
  <div class="meta"><span>Runs {e(runs_label)}</span>{commit}<span>Formats {e(", ".join(s["formats"]))}</span>
  <span>Generated {e(analysis.generated_at[:16].replace("T", " "))} UTC</span></div>
</header>
<nav class="jump" aria-label="Sections"><a href="#summary">Summary</a><a href="#clusters">Failure clusters</a>
<a href="#failures">New failures</a><a href="#flaky">Flaky tests</a><a href="#trend">Trend</a></nav>
<main>
<h1 class="verdict {tone}">{e(headline)}</h1>
<p class="lede">{e(lede)}</p>
{llm}
<section id="summary" aria-labelledby="h-summary">
<h2 id="h-summary">Summary</h2>
<p class="sub">Latest result for each of the {s["tests"]} tests across the analysed runs.</p>
{_summary(analysis)}
</section>
<section id="clusters" aria-labelledby="h-clusters">
<h2 id="h-clusters">Failure clusters</h2>
<p class="sub">Failures grouped by error signature (numbers, ids, paths and timestamps removed), ranked by impact:
tests affected, runs it appeared in, whether it is new, and how blocking the category is. Open a tag for details.</p>
{_clusters(analysis)}
</section>
<section id="failures" aria-labelledby="h-failures">
<h2 id="h-failures">New failures and known failures</h2>
<p class="sub">Known failures are in the baseline or failed in an earlier run.</p>
<div class="two">
{_failure_table(analysis.new_failures, "New failures", "Nothing new is failing.")}
{_failure_table(analysis.known_failures, "Known failures", "No known failures.")}
</div>
</section>
<section id="flaky" aria-labelledby="h-flaky">
<h2 id="h-flaky">Flaky tests</h2>
<p class="sub">A test is flaky when it passed only after a retry, passed and failed on the same commit and config,
or flipped between pass and fail at least three times above the threshold rate.</p>
{_flaky(analysis)}
</section>
<section id="trend" aria-labelledby="h-trend">
<h2 id="h-trend">Trend</h2>
{_trend(analysis)}
</section>
</main>
<footer>Categories, likely owners and next steps come from pattern matching on messages and stack traces.
Treat them as a starting point for triage, not a diagnosis.</footer>
</div>
</body>
</html>
"""
