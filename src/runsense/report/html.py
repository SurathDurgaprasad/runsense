"""Single-file HTML report. No external fonts, scripts or images.

Design: a signal board, the same identity as the landing page. Each failure cluster
sits on one of four signal tracks, and the lamp shape always travels with its word,
so colour is never the only cue: a red square for a new failure, a blue circle for an
environment problem (network, config, infra), an amber triangle for flaky, a grey bar
for a known failure. Cool grey "trackside" base, condensed DIN-like headings from
local fonts only (the upload UI's CSP allows no font downloads). Light and dark follow
the reader's system setting; print is always light.
"""

from __future__ import annotations

from html import escape

from ..analysis import Analysis
from .markdown import CATEGORY_LABELS

# (key, word, what to do). Shared with the landing page builder (demo/build_demo.py).
SIGNALS = [
    ("reg", "New", "Blocks the gate. Fix today."),
    ("env", "Environment", "Fix the pipeline, not the tests."),
    ("flk", "Flaky", "Harden or quarantine."),
    ("old", "Known", "Failed before. Give it an owner."),
]
ENV_CATEGORIES = {"network", "environment_config", "infra_oom"}


def signal_of(category: str, is_new: bool, flaky_members, test_ids) -> str:
    """Which signal track a cluster sits on. All-flaky first, then environment, then new or known."""
    if flaky_members and set(flaky_members) >= set(test_ids):
        return "flk"
    if category in ENV_CATEGORIES:
        return "env"
    return "reg" if is_new else "old"


BRAND = ('<svg width="18" height="28" viewBox="0 0 22 34" aria-hidden="true"><rect width="22" height="34" rx="6" '
         'fill="#162026"/><rect x="6" y="5" width="10" height="7" fill="#FF4B4B"/><circle cx="11" cy="17.5" r="4.2" '
         'fill="#5FA0FF"/><path d="M11 23 16 30H6z" fill="#FFC23D"/></svg>')

CSS = """
:root{color-scheme:light dark;
  --bg:#e9edec; --panel:#ffffff; --well:#f3f6f5; --ink:#152027; --muted:#4c585f; --rule:#c6cfd2;
  --red:#b3132b; --amber:#835400; --blue:#1c56b0; --grey:#5b656b; --green:#1e7449;
  --g-red:#c8172f; --g-err:#7a1d24; --g-amber:#b07800; --g-blue:#2563c9; --g-grey:#6c767c; --g-pass:#b9c7c3;
  --g-green:#2e8b57; --on-red:#ffffff; --housing:#162026;
  --display:"Barlow Semi Condensed","Bahnschrift SemiCondensed","Bahnschrift","DIN Alternate","Roboto Condensed","Arial Narrow",sans-serif;
  --body:"Barlow","Segoe UI",system-ui,-apple-system,"Helvetica Neue",sans-serif;
  --code:"Cascadia Mono","Cascadia Code",Consolas,"SF Mono","SFMono-Regular",Menlo,monospace;
}
@media screen and (prefers-color-scheme:dark){:root{
  --bg:#1b2226; --panel:#232c31; --well:#1d2529; --ink:#e8eeec; --muted:#a8b3b8; --rule:#3a464d;
  --red:#ff7474; --amber:#f3bc46; --blue:#82aeff; --grey:#a9b3b9; --green:#6bd7a2;
  --g-red:#ff6b6b; --g-err:#c2485a; --g-amber:#f3bc46; --g-blue:#7aa8ff; --g-grey:#9ca7ad; --g-pass:#4a5a60;
  --g-green:#6bd7a2; --on-red:#152027}}
*{box-sizing:border-box;min-width:0}
html{background:var(--bg);color:var(--ink);font:16px/1.55 var(--body);font-variant-numeric:tabular-nums}
body{margin:0;overflow-x:clip}
a{color:inherit;text-underline-offset:3px}
:focus-visible{outline:3px solid var(--blue);outline-offset:2px;border-radius:2px}
code,pre{font-family:var(--code)}
.wrap{max-width:1120px;margin:0 auto;padding:24px 22px 64px}
header.top{display:flex;flex-wrap:wrap;gap:8px 24px;align-items:center;justify-content:space-between;
  border-bottom:2px solid var(--ink);padding-bottom:12px}
.mark{display:flex;align-items:center;gap:9px;font:700 21px/1 var(--display)}
.meta{color:var(--muted);font-size:14px;display:flex;flex-wrap:wrap;gap:4px 18px}
.meta code{font-size:13px;color:var(--ink)}
nav.jump{display:flex;flex-wrap:wrap;gap:0 20px;font-size:15px;margin:6px 0 0}
nav.jump a{display:inline-flex;align-items:center;min-height:44px;color:var(--muted);font-weight:600;text-decoration:none}
nav.jump a:hover{color:var(--ink);text-decoration:underline}
/* signal heads: a dark housing with one lit lamp; the lamp shape goes with the word */
.head{display:inline-grid;place-items:center;width:30px;height:38px;border-radius:8px 8px 5px 5px;
  background:var(--housing);box-shadow:inset 0 0 0 2px #2e3b42;flex:none}
.head i{display:block;width:16px;height:16px;background:var(--lamp)}
.t-reg{--lamp:#ff4b4b;--c:var(--red);--g:var(--g-red)}
.t-env{--lamp:#5fa0ff;--c:var(--blue);--g:var(--g-blue)}
.t-flk{--lamp:#ffc23d;--c:var(--amber);--g:var(--g-amber)}
.t-old{--lamp:#d5dde0;--c:var(--grey);--g:var(--g-grey)}
.t-ok{--lamp:#3ddc84;--c:var(--green);--g:var(--g-green)}
.t-env .head i,.t-ok .head i,.head.t-env i,.head.t-ok i{border-radius:50%}
.t-flk .head i,.head.t-flk i{clip-path:polygon(50% 4%,100% 96%,0 96%)}
.t-old .head i,.head.t-old i{width:18px;height:6px}
.mini{display:inline-block;width:11px;height:11px;background:var(--g);flex:none}
.t-env .mini{border-radius:50%} .t-flk .mini{clip-path:polygon(50% 0,100% 100%,0 100%)}
.t-old .mini{background:transparent;box-shadow:inset 0 0 0 2px var(--g)}
/* verdict */
.vb{display:flex;gap:18px;align-items:flex-start;margin:34px 0 8px;padding-top:18px;border-top:10px solid var(--g)}
.vb .head{width:44px;height:56px;border-radius:11px 11px 6px 6px;margin-top:4px}
.vb .head i{width:24px;height:24px}.vb.t-old .head i{width:26px;height:8px}
.verdict{margin:0;font:700 clamp(34px,6vw,64px)/1.0 var(--display);letter-spacing:-.01em;max-width:18ch}
.verdict.block{color:var(--red)} .verdict.warn{color:var(--amber)} .verdict.ok{color:var(--green)}
.lede{max-width:68ch;color:var(--muted);margin:0 0 28px;font-size:17px}
section{margin-top:56px}
h2{font:700 30px/1.1 var(--display);margin:0 0 6px;padding-top:12px;border-top:2px solid var(--ink)}
.sub{color:var(--muted);margin:0 0 20px;max-width:72ch}
/* summary: one proportional strip */
.strip{display:flex;height:24px;border-radius:4px;overflow:hidden;background:var(--rule)}
.strip span{display:block;height:100%}
.legend{display:flex;flex-wrap:wrap;gap:6px 22px;margin:12px 0 0;padding:0;list-style:none;font-size:15px}
.legend li{display:flex;align-items:center;gap:8px}
.legend i{width:12px;height:12px;border-radius:2px;display:inline-block}
.legend strong{font:700 21px/1 var(--display)}
.c-pass{background:var(--g-pass)} .c-flaky{background:var(--g-amber)} .c-fail{background:var(--g-red)}
.c-error{background:var(--g-err)} .c-skip{background:transparent;box-shadow:inset 0 0 0 2px var(--g-grey)}
.strip .c-skip{background:repeating-linear-gradient(135deg,var(--g-grey) 0 2px,transparent 2px 6px);box-shadow:none}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:0 16px;margin:22px 0 0;
  padding-top:10px;border-top:2px solid var(--ink)}
.facts div{padding:10px 0}
.facts dt{color:var(--muted);font-size:14px} .facts dd{margin:0;font:700 clamp(30px,4vw,44px)/1.05 var(--display)}
.facts .hot dd{color:var(--red)}
/* cluster rack: one card per cause, the edge carries the signal */
.rack{display:grid;gap:12px}
.key{display:flex;flex-wrap:wrap;gap:6px 20px;margin:0 0 16px;padding:0;list-style:none;font-size:15px;color:var(--muted)}
.key li{display:flex;align-items:center;gap:7px}.key b{color:var(--ink);font-weight:600}
details.tag{position:relative;background:var(--panel);border:1px solid var(--rule);border-left:8px solid var(--g);
  border-radius:4px 10px 10px 4px}
details.tag.t-old{border-left-style:dashed}
details.tag>summary{list-style:none;cursor:pointer;display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 20px;
  padding:16px 20px 16px 44px;position:relative}
details.tag>summary::-webkit-details-marker{display:none}
details.tag>summary::before{content:"";position:absolute;left:16px;top:22px;width:9px;height:9px;
  border-right:2px solid var(--muted);border-bottom:2px solid var(--muted);transform:rotate(-45deg);transition:transform .15s}
details.tag[open]>summary::before{transform:rotate(45deg)}
details.tag[open]>summary{border-bottom:1px solid var(--rule)}
details.tag:target{box-shadow:0 0 0 3px var(--g)}
.tag-title{font:700 21px/1.2 var(--display)}
.tag-title small{font:500 14px var(--body);color:var(--muted);margin-left:10px}
.sigword{display:flex;align-items:center;gap:7px;font-weight:700;font-size:15px;color:var(--c);margin-bottom:2px}
.sig{grid-column:1/-1;font:13.5px/1.45 var(--code);background:var(--well);border-radius:4px;padding:6px 10px;
  overflow-wrap:anywhere}
.impact{text-align:right;font:700 32px/1 var(--display);color:var(--c)}
.impact span{display:block;font:400 12px var(--body);color:var(--muted)}
.badges{grid-column:1/-1;display:flex;flex-wrap:wrap;gap:6px}
.badge{font-size:13px;font-weight:600;padding:1px 9px;border-radius:999px;border:1.5px solid var(--rule);color:var(--muted)}
.badge.new{border-color:var(--red);color:var(--red)} .badge.flaky{border-color:var(--amber);color:var(--amber)}
.tag-body{padding:16px 20px 20px 44px;display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:22px}
.tag-body h3{font:600 15px var(--body);color:var(--muted);margin:0 0 6px}
.tag-body ul{margin:0;padding-left:18px}
.tag-body li{margin:2px 0}
pre{font-size:12.5px;line-height:1.5;background:var(--well);border:1px solid var(--rule);padding:10px 12px;border-radius:6px;
  overflow:auto;max-height:260px;white-space:pre-wrap;overflow-wrap:anywhere;margin:0 0 14px}
.tests li code{font-size:13px;overflow-wrap:anywhere}
.att{font-size:13px;color:var(--muted)}
/* tables */
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:28px}
.tw{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14.5px}
caption{text-align:left;font:700 20px var(--display);padding-bottom:8px}
th{text-align:left;font-weight:600;font-size:14px;color:var(--muted);border-bottom:2px solid var(--ink);padding:6px 10px 6px 0}
td{border-bottom:1px solid var(--rule);padding:8px 10px 8px 0;vertical-align:top}
td code{font-size:13px;overflow-wrap:anywhere}
td .msg{color:var(--muted);font-size:13.5px;display:block;margin-top:2px;overflow-wrap:anywhere}
td a{display:inline-flex;align-items:center;min-height:32px;font-family:var(--code);font-size:13px}
.num{text-align:right}
.score{display:flex;align-items:center;gap:8px;font-weight:600}
.score i{display:block;height:8px;border-radius:4px;background:var(--g-amber);min-width:3px}
.hist{display:inline-flex;gap:3px}
.hist i{display:inline-grid;place-items:center;width:18px;height:22px;border-radius:3px;font:700 12px var(--display);
  font-style:normal;background:var(--g-pass);color:var(--ink)}
.hist .F{background:var(--g-red);color:var(--on-red)} .hist .K{background:var(--g-amber);color:#152027}
.hist .S{background:transparent;box-shadow:inset 0 0 0 1.5px var(--rule);color:var(--muted)}
.empty{padding:16px 18px;background:var(--panel);border:1px solid var(--rule);border-left:8px solid var(--g-green);
  border-radius:4px 10px 10px 4px;max-width:60ch}
/* trend */
figure{margin:0}
.chart{background:var(--panel);border:1px solid var(--rule);border-radius:10px;padding:14px 10px 6px}
.chart svg{display:block;width:100%;height:auto}
.chart text{font-family:var(--body);fill:var(--muted)}
.chart text.last{fill:var(--ink);font-weight:600}
.chart line{stroke:var(--rule)}
.b-passed{fill:var(--g-pass)} .b-flaky{fill:var(--g-amber)} .b-failed{fill:var(--g-red)} .b-error{fill:var(--g-err)}
.b-skipped{fill:var(--g-grey);fill-opacity:.35}
figcaption{color:var(--muted);font-size:14px;margin-top:8px}
details.plain{margin-top:12px} details.plain summary{cursor:pointer;color:var(--muted);font-weight:600;min-height:44px;
  display:flex;align-items:center;width:max-content;max-width:100%}
.skipped{max-width:1120px;margin:16px auto 0;padding:12px 18px;background:var(--panel);border:1px solid var(--rule);
  border-left:8px solid var(--g-amber);border-radius:4px 10px 10px 4px;font-size:14px}
.skipped ul{margin:4px 0}
footer{margin-top:64px;padding-top:14px;border-top:2px solid var(--ink);color:var(--muted);font-size:14px;max-width:80ch}
@media (max-width:820px){.two,.tag-body{grid-template-columns:minmax(0,1fr)}.tag-body,details.tag>summary{padding-left:38px}
  details.tag>summary::before{left:13px}}
@media (max-width:520px){.wrap{padding:18px 16px 48px}.vb{gap:12px}.vb .head{width:34px;height:44px}.vb .head i{width:18px;height:18px}}
@media (prefers-reduced-motion:no-preference){details.tag[open] .tag-body{animation:drop .18s ease-out}}
@media (prefers-reduced-motion:reduce){details.tag>summary::before{transition:none}}
@keyframes drop{from{opacity:0;transform:translateY(-4px)}to{opacity:1;transform:none}}
@media print{:root{color-scheme:light}details.tag .tag-body{display:grid}html{background:#fff}}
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
    hot = ' class="hot"'
    dl = "".join(f'<div{hot if k == "New failures" and v else ""}><dt>{e(k)}</dt><dd>{e(v)}</dd></div>'
                 for k, v in facts)
    return (f'<div class="strip" role="img" aria-label="Result mix of {s["tests"]} tests">{strip}</div>'
            f'<ul class="legend">{legend}</ul><dl class="facts">{dl}</dl>')


def _clusters(analysis: Analysis) -> str:
    if not analysis.clusters:
        return '<p class="empty">No failures in the latest results, so there is nothing to cluster.</p>'
    words = {k: (w, todo) for k, w, todo in SIGNALS}
    used = []
    for c in analysis.clusters:
        sig = signal_of(c.category, c.is_new, c.flaky_members, c.test_ids)
        if sig not in used:
            used.append(sig)
    key = "".join(f'<li class="t-{k}"><span class="mini" aria-hidden="true"></span><b>{e(w)}</b> {e(todo)}</li>'
                  for k, w, todo in SIGNALS if k in used)
    out = [f'<ul class="key" aria-label="Signals">{key}</ul><div class="rack">']
    for i, c in enumerate(analysis.clusters):
        sig = signal_of(c.category, c.is_new, c.flaky_members, c.test_ids)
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
            f'<details class="tag t-{sig}" id="cluster-{e(c.id)}"{" open" if i == 0 else ""}>'
            f'<summary><div><div class="sigword"><span class="mini" aria-hidden="true"></span>{e(words[sig][0])}</div>'
            f'<div class="tag-title">{e(_cat(c.category))}<small>cluster {e(c.id)}</small></div></div>'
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
    return (f'<div class="tw"><table><caption>{e(caption)} ({len(rows)})</caption>'
            f"<thead><tr><th>Test</th><th>Category</th><th>Cluster</th></tr></thead><tbody>{body}</tbody></table></div>")


HIST_WORDS = {"P": "passed", "F": "failed", "K": "passed on retry", "S": "skipped"}


def _flaky(analysis: Analysis) -> str:
    if not analysis.flaky:
        return '<p class="empty">No flaky tests detected across the analysed runs.</p>'
    rows = []
    for f in analysis.flaky:
        hist = "".join(f'<i class="{ch}" aria-hidden="true">{ch}</i>' for ch in f.history[-20:])
        said = ", ".join(HIST_WORDS[ch] for ch in f.history[-20:])
        rows.append(
            f'<tr><td><div class="score"><i style="width:{max(f.score, .03) * 60:.0f}px"></i>{f.score:.2f}</div></td>'
            f'<td><code>{e(f.name)}</code><span class="msg">{e(f.suite)}</span></td>'
            f'<td><span class="hist" role="img" aria-label="History, oldest first: {e(said)}">{hist}</span></td>'
            f'<td>{e("; ".join(f.reasons))}</td></tr>')
    quarantine = "\n".join(q.test_id for q in analysis.quarantine)
    return ('<div class="tw"><table><thead><tr><th>Score</th><th>Test</th><th>History, oldest first</th><th>Why it is flaky</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            '<p class="sub" style="margin-top:10px">History letters: P passed, F failed, K passed only after a retry, '
            'S skipped.</p>'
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
        parts.append(f'<line x1="{pad_l}" x2="{w}" y1="{y:.1f}" y2="{y:.1f}" stroke-width="1"/>'
                     f'<text x="{pad_l - 8}" y="{y + 4:.1f}" text-anchor="end" font-size="12">{round(peak * frac)}</text>')
    colors = ["passed", "flaky", "failed", "error", "skipped"]
    last = ' class="last"'
    for i, r in enumerate(runs):
        x = pad_l + i * slot + (slot - bar) / 2
        y = h - pad_b
        for key in colors:
            v = r["counts"].get(key, 0)
            if not v:
                continue
            hh = v * scale
            y -= hh
            parts.append(f'<rect class="b-{key}" x="{x:.1f}" y="{y:.1f}" width="{bar:.1f}" height="{hh:.1f}">'
                         f'<title>{e(r["run_id"])}: {v} {key}</title></rect>')
        cx = x + bar / 2
        parts.append(f'<text x="{cx:.1f}" y="{h - pad_b + 18}" text-anchor="middle" font-size="12.5"'
                     f'{last if r.get("is_input") and i == n - 1 else ""}>{e(r["run_id"])}</text>'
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
            '<details class="plain"><summary>Show the numbers</summary><div class="tw"><table><thead><tr><th>Run</th><th>Started (UTC)</th>'
            '<th>Commit</th><th class="num">Passed</th><th class="num">On retry</th><th class="num">Failed</th>'
            f'<th class="num">Skipped</th><th class="num">Pass rate</th></tr></thead><tbody>{table_rows}</tbody></table></div></details>')


TONE_SIGNAL = {"block": "reg", "warn": "flk", "ok": "ok"}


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
  <div class="mark">{BRAND}runsense</div>
  <div class="meta"><span>Runs {e(runs_label)}</span>{commit}<span>Formats {e(", ".join(s["formats"]))}</span>
  <span>Generated {e(analysis.generated_at[:16].replace("T", " "))} UTC</span></div>
</header>
<nav class="jump" aria-label="Sections"><a href="#summary">Summary</a><a href="#clusters">Failure clusters</a>
<a href="#failures">New failures</a><a href="#flaky">Flaky tests</a><a href="#trend">Trend</a></nav>
<main>
<div class="vb t-{TONE_SIGNAL[tone]}"><span class="head" aria-hidden="true"><i></i></span>
<h1 class="verdict {tone}">{e(headline)}</h1></div>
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
tests affected, runs it appeared in, whether it is new, and how blocking the category is. Open a cause for details.</p>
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
