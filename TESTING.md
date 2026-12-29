# Testing runsense

## How to run

```powershell
cd runsense
.venv\Scripts\python -m pip install -e ".[dev]"   # once
.venv\Scripts\python -m pytest                    # whole suite
.venv\Scripts\python -m pytest -v tests\test_mcp_server.py   # one file
```

Linux / macOS:

```bash
cd runsense
.venv/bin/python -m pip install -e ".[dev]"     # once
.venv/bin/python -m pytest
# or, without installing (pytest, mcp and PyYAML present):
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider
```

The suite makes no network calls. The MCP tests start the real stdio server as a subprocess (`python -m runsense.mcp_server`, with `PYTHONPATH=src` so it runs from the source tree) and stop it at the end of each test. They drive the session with `anyio.run`, so no pytest async plugin is needed. The LLM tests use a fake client. The upload UI test starts the server on `127.0.0.1` with a random port and talks to it with `urllib` (proxies disabled).

To regenerate the multi-run fixtures (the output is deterministic): `.venv\Scripts\python scripts\generate_fixtures.py` (Linux/macOS: `.venv/bin/python scripts/generate_fixtures.py`).

To regenerate the sample report in `examples/` (exit code 1 is expected: the sample gate fails):

```bash
runsense gate --results fixtures/runs --max-new-failures 0 \
  --html examples/report.html --json examples/report.json --md examples/report.md
python demo/build_demo.py      # then rebuild the landing page
```

## Latest run (2026-12-29, render-free branch: backend on Render's free plan)

Platform: Linux, Python 3.13, Node 22 for the script syntax check. Command:
`.venv/bin/python -m pytest -q -p no:cacheprovider`.

```
139 passed
```

**139 passed, 0 failed, 0 skipped.** `test_hosting.py` now checks `render.yaml` (one free Docker web service, keys from Render's Blueprint spec, health check on the real `/healthz` route, `USE_SERVER_KEY="0"`, no secrets) and that the Dockerfile command parses with `PORT` set to 10000 and with the 7860 fallback; the old front-matter test is gone with the files it checked, and a guard checks they stay removed. `node --check` passes for `byok.js`, `config.js` and `upload.js`.

## Run on the open-source branch (2026-12-29: bring your own key, free hosting)

Platform: Linux, Python 3.13, pytest 9.1.1, mcp 2.3.0, PyYAML (preinstalled), Node 22 for the
script syntax check; the `anthropic` package is not installed (the LLM and key tests use fakes).
Command: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider`.

```
139 passed
```

**139 passed, 0 failed, 0 skipped.** New on this branch: 11 in `test_web.py` (bring your own key, CORS, static scripts), 2 in `test_llm.py` (key hidden in repr, env key ignored for the web), and `test_hosting.py` rewritten for the free hosting files and the workflows.

## Run before the open-source branch (2026-12-29, after carrying over the hosted pieces)

**123 passed, 0 failed, 0 skipped.** New since 2026-12-27 at that time: `test_web.py` (11), `test_hosting.py` (3), one each in `test_loader.py` (paths kept as given), `test_llm.py` (redaction); `test_mcp_server.py` also calls `explain_failure`.

| File | Tests | Covers |
|---|---|---|
| tests/test_web.py | 22 | Multipart file names made safe; rate-limit key taken from the proxy-added X-Forwarded-For hop; each uploaded file is one run, unreadable files listed on the report; files sharing a run id joined like the CLI; files without a run id keep upload order; nothing readable gives no report; rate limiter window; form text; `serve` reads `PORT`; real localhost round trip (`/healthz`, page with CSP, upload → report, unreadable upload → 422, rate limit → 429); non-multipart POST → 400. Bring your own key (fake Claude client): header key used for that request; no header → template mode even with `ANTHROPIC_API_KEY` set; server key only with `USE_SERVER_KEY=1`; a rejected key keeps the report and gives a note; malformed key → 400; the plain form honours the header; the key never appears in the response, headers, stdout or stderr. CORS for the Pages origin and localhost, not others; extra origins from env; page scripts served, nothing else under `/static/`; key panel text and an empty password field |
| tests/test_hosting.py | 6 | Dockerfile (uid 1000, `${PORT:-7860}`, no secrets, command parses with the CLI for PORT 10000 and 7860); `render.yaml` Blueprint (free Docker web service, `/healthz`, `USE_SERVER_KEY="0"`, no secrets); Pages and test workflows only; old hosting files gone; the demo site builds with no placeholders, no pricing, and every local link present; landing and upload scripts pass `node --check` |

## Earlier run (2026-12-27, laptop build)

Platform: Windows 11, Python 3.14.4, pytest 9.2.0, pytest-asyncio 1.5.0, mcp 2.4.1.

```
============================ 107 passed in 12.34s =============================
```

**107 passed, 0 failed, 0 skipped, 0 errors.**

| File | Tests | Covers |
|---|---|---|
| tests/test_parsers.py | 16 | Format detection. Surefire statuses, `flakyFailure` -> flaky, `rerunFailure` -> retries, properties -> run metadata. pytest junitxml (file attribute, setup error phase, skip). Nested testsuites, and a message taken from the body when there is no attribute. Playwright: flaky/unexpected/skipped/timedOut, retries, attachments, ANSI stripped, suite titles. pytest-json-report: rerun -> flaky, error at setup, xfail. Eggplant CSV: one run per row, message from LogFile, RunID column, Error status. Standalone LogFile. Broken, unknown and missing files -> ParseError |
| tests/test_loader.py | 8 | Globs, directory recursion, Eggplant LogFile de-duplication, files merged by run id, files without an id sharing one run, CLI overrides, timestamp order, globs skipping non-result files, input paths kept as given (no absolute local paths in reports) |
| tests/test_signature.py | 7 | Normalisation of numbers, line numbers, uuids, hex, timestamps, Windows and POSIX paths, ANSI and whitespace. Fallback to the stack trace. Length bound |
| tests/test_categorize.py | 24 | 18 parametrised message -> category cases across all categories. Setup phase, hook failures, stack-trace fallback, owner heuristics (product/test/infra, flaky -> test, runtime error in product code -> product), next steps for every category |
| tests/test_flaky.py | 10 | Stable pass and stable fail are not flaky. A single regression is not flaky. A one-off blip is not flaky. Flips above the threshold, configurable threshold, mixed results on the same commit+config, a different config is not mixed, pass after retry / Playwright flaky, skips ignored, quarantine ordering and min-score |
| tests/test_history_baseline.py | 3 | SQLite round trip, upsert of re-ingested runs, exclude/limit; baseline from runs, save/load, known by id or signature, quarantine; baseline load errors |
| tests/test_analysis.py | 10 | Clustering by signature and ranking by impact; summary counts and pass rate; new vs known from history and baseline; a new failure mode is new; latest result per test; flaky + quarantine through the pipeline; trends; JSON-serialisable |
| tests/test_gate.py | 5 | Gate fails on new failures, the threshold, `ignore_flaky`, quarantine never blocks, serialisation |
| tests/test_reports.py | 6 | JSON keys; Markdown PR comment (gate line, tables, `<details>`, pipe escaping); HTML is self-contained (no http(s) src/href, no @import), has all sections and an inline SVG, escapes untrusted messages, handles an empty analysis |
| tests/test_llm.py | 6 | Missing key raises; key read from env; model override by env; refusal -> None; prompt content (fake client, no network); secrets and e-mail addresses redacted from the prompt |
| tests/test_cli.py | 9 | `analyze` writes all three formats. Gate exit 1 / 0. Gate with history db + baseline + `--ignore-flaky` on the fixture story. Exit 2 for no files matched, broken XML, missing baseline, missing `--results`, negative threshold. `flaky` JSON and TXT quarantine output. `--llm-summary` without a key only warns. `python -m runsense` subprocess |
| tests/test_mcp_server.py | 2 | Real stdio session through `mcp.Client`: list_tools, explain_failure, analyze_results, list_clusters (category filter), get_flaky_tests, gate_check (fail and pass), render_markdown. Readable tool errors for bad paths, a bad threshold, an empty explain_failure message and missing inputs |
| tests/test_model.py | 3 | Model round trips and status helpers |

TDD note: I wrote each test file before its module and ran it to see it fail first (a missing module or a failed assertion), then wrote the implementation. One exception: `history.py` and `baseline.py` were written in the same step as their test file, before the tests were run.

## Manual checks done (2026-12-27)

- `runsense gate --results fixtures/runs --max-new-failures 0 ...` exits 1, with 7 new failures and 5 known. `--max-new-failures 7` exits 0. `--results nope/*.xml` exits 2 with `no result files match`.
- Regenerated `examples/report.html`, `report.md` and `report.json` from the fixtures.
- Opened the HTML report in headless Edge and reviewed full-page screenshots. Checked layout, the cluster tags, the flaky history strips and the SVG trend chart. Fixed long test ids overflowing the cluster cards. The only `http` text in the file is inside an escaped error message; there are no external resources.
- Started the installed `runsense-mcp.exe` entry point from a separate MCP client script and got all 5 tools back from `list_tools`. A `gate_check` call returned "gate FAILED: 6 new failure(s) ... 1 ignored (flaky/quarantined)".
- Checked afterwards that no `python` or `msedge` processes from these checks were still running.

## Known gaps

- **Eggplant**: the layout is an assumed, documented one (RunHistory.csv + tab-separated LogFile.txt). Real Eggplant Functional and DAI exports vary. DAI's REST/JSON results and Eggplant XML results are not parsed.
- **Heuristics**: category, likely owner and next steps are regex rules. They work on English messages from common frameworks; anything else becomes "unclassified". Clustering uses only the first meaningful line, so generic messages such as `assert <n> == <n>` from unrelated tests can share a cluster.
- **Flakiness**: there is no time decay or windowing; every stored run counts equally. The same-commit rule needs commit metadata, from the files or `--commit`. A test whose id changes (renamed or re-parametrised) starts a new history.
- **LLM summary**: tested only with a fake client. The real request uses the `anthropic` SDK beta `fallbacks` parameter, which has not been exercised against the live API. It needs `pip install -e ".[llm]"`, which the suite does not need and was not installed. The same holds for the bring-your-own-key path of the upload page.
- **Scale**: no load testing. Each analysis reads the whole history db into memory, which suits hundreds of runs, not hundreds of thousands. File opens are slow on this machine (probably antivirus scanning), so loading the full fixture set takes 1 to 6 seconds.
- **Not done by design**: nothing is posted to a PR, and the GitHub Actions snippet in the README is text only. The repository's own CI (`.github/workflows/tests.yml`) runs pytest.
- **Upload UI**: analyses only the uploaded files (no baseline, no history db); the rate limit is in memory, per instance; no login. `docker build`, a GitHub Pages deploy and a Render deploy were not run here (no Docker, no accounts). The upload page was not opened in a real browser here (none available): its scripts pass `node --check` and the server side is tested.
- **Not carried over from the cloud build** (`origin/main` history): outage/incident detection (many tests failing the same environmental way in one run), "subject" extraction (locator, image, env var, host) and per-cause confidence, the standup note, per-cause structured AI triage, and `analyze --fail-on-new` (use `runsense gate`). The landing page was not opened in a browser here (none available); its build is tested.
- The HTML report was reviewed only in headless Edge at desktop width. Responsive CSS is present for narrow screens, but no mobile screenshot was taken.

## Run on Linux with packages installed (2026-12-29)

Node 24.24, Python 3.13, on a cloud machine with each project's listed packages installed.

`PYTHONPATH=src python3 -m pytest -q`: 123 passed.
