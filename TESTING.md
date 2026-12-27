# Testing runsense

## How to run

```powershell
cd runsense
.venv\Scripts\python -m pip install -e ".[dev]"   # once
.venv\Scripts\python -m pytest                    # whole suite
.venv\Scripts\python -m pytest -v tests\test_mcp_server.py   # one file
```

The suite makes no network calls. The MCP tests start the real stdio server as a subprocess (`python -m runsense.mcp_server`) and stop it at the end of each test. The LLM tests use a fake client.

To regenerate the multi-run fixtures (the output is deterministic): `.venv\Scripts\python scripts\generate_fixtures.py`.

## Latest run (2026-12-27)

Platform: Windows 11, Python 3.14.4, pytest 9.2.0, pytest-asyncio 1.5.0, mcp 2.4.1.

```
============================ 107 passed in 12.34s =============================
```

**107 passed, 0 failed, 0 skipped, 0 errors.**

| File | Tests | Covers |
|---|---|---|
| tests/test_parsers.py | 16 | Format detection. Surefire statuses, `flakyFailure` -> flaky, `rerunFailure` -> retries, properties -> run metadata. pytest junitxml (file attribute, setup error phase, skip). Nested testsuites, and a message taken from the body when there is no attribute. Playwright: flaky/unexpected/skipped/timedOut, retries, attachments, ANSI stripped, suite titles. pytest-json-report: rerun -> flaky, error at setup, xfail. Eggplant CSV: one run per row, message from LogFile, RunID column, Error status. Standalone LogFile. Broken, unknown and missing files -> ParseError |
| tests/test_loader.py | 7 | Globs, directory recursion, Eggplant LogFile de-duplication, files merged by run id, files without an id sharing one run, CLI overrides, timestamp order, globs skipping non-result files |
| tests/test_signature.py | 7 | Normalisation of numbers, line numbers, uuids, hex, timestamps, Windows and POSIX paths, ANSI and whitespace. Fallback to the stack trace. Length bound |
| tests/test_categorize.py | 24 | 18 parametrised message -> category cases across all categories. Setup phase, hook failures, stack-trace fallback, owner heuristics (product/test/infra, flaky -> test, runtime error in product code -> product), next steps for every category |
| tests/test_flaky.py | 10 | Stable pass and stable fail are not flaky. A single regression is not flaky. A one-off blip is not flaky. Flips above the threshold, configurable threshold, mixed results on the same commit+config, a different config is not mixed, pass after retry / Playwright flaky, skips ignored, quarantine ordering and min-score |
| tests/test_history_baseline.py | 3 | SQLite round trip, upsert of re-ingested runs, exclude/limit; baseline from runs, save/load, known by id or signature, quarantine; baseline load errors |
| tests/test_analysis.py | 10 | Clustering by signature and ranking by impact; summary counts and pass rate; new vs known from history and baseline; a new failure mode is new; latest result per test; flaky + quarantine through the pipeline; trends; JSON-serialisable |
| tests/test_gate.py | 5 | Gate fails on new failures, the threshold, `ignore_flaky`, quarantine never blocks, serialisation |
| tests/test_reports.py | 6 | JSON keys; Markdown PR comment (gate line, tables, `<details>`, pipe escaping); HTML is self-contained (no http(s) src/href, no @import), has all sections and an inline SVG, escapes untrusted messages, handles an empty analysis |
| tests/test_llm.py | 5 | Missing key raises; key read from env; model override by env; refusal -> None; prompt content (fake client, no network) |
| tests/test_cli.py | 9 | `analyze` writes all three formats. Gate exit 1 / 0. Gate with history db + baseline + `--ignore-flaky` on the fixture story. Exit 2 for no files matched, broken XML, missing baseline, missing `--results`, negative threshold. `flaky` JSON and TXT quarantine output. `--llm-summary` without a key only warns. `python -m runsense` subprocess |
| tests/test_mcp_server.py | 2 | Real stdio session through `mcp.Client`: list_tools, analyze_results, list_clusters (category filter), get_flaky_tests, gate_check (fail and pass), render_markdown. Readable tool errors for bad paths, a bad threshold and missing inputs |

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
- **LLM summary**: tested only with a fake client. The real request uses the `anthropic` SDK beta `fallbacks` parameter, which has not been exercised against the live API. It needs `pip install -e ".[llm]"`, which the suite does not need and was not installed.
- **Scale**: no load testing. Each analysis reads the whole history db into memory, which suits hundreds of runs, not hundreds of thousands. File opens are slow on this machine (probably antivirus scanning), so loading the full fixture set takes 1 to 6 seconds.
- **Not done by design**: nothing is posted to a PR, no CI is set up, and the GitHub Actions snippet in the README is text only.
- The HTML report was reviewed only in headless Edge at desktop width. Responsive CSS is present for narrow screens, but no mobile screenshot was taken.
