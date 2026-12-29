# RunSense

**Know why the build is red: RunSense groups CI test failures by cause, flags flaky tests and tells you what to fix first.**

Free and open source (MIT). Runs on your laptop, in CI, or on a free server of your own.

<!-- Add a screenshot here: docs/screenshot.png (the upload page or a report). -->

**Live demo:** coming soon (link placeholder). Until then, build the demo site locally (see [Run locally](#run-locally)) or open the sample report in [`examples/report.html`](examples/report.html).

## What it does

RunSense reads test results from four kinds of tools and converts them into one model. It groups failures that share an error signature into clusters and puts each cluster in a category. It separates new failures from known ones, scores flaky tests across runs, and gates the build. Output is a single-file HTML report, JSON and Markdown (for a PR comment). The same functions are available over MCP, and an upload page turns dropped files into a report.

All sample data in this repository is made up (a fictional "Larkspur" shop). RunSense makes no network calls, except the optional AI summary, which is off unless you add a Claude API key.

## Features

- **Parsers**:
  - JUnit XML: generic, Maven Surefire (including `flakyFailure`/`rerunFailure`), `pytest --junitxml`, and nested `<testsuites>`.
  - Playwright JSON reporter: retries, the `flaky` status, attachment paths.
  - pytest-json-report: `rerun` entries, xfail/xpass.
  - Eggplant Functional/DAI-style results: `RunHistory.csv` + `LogFile.txt`. See [Eggplant format](#eggplant-format-assumed).
- **Normalised model**: suite, test id, name, file, status (`passed`/`failed`/`error`/`skipped`/`flaky`), duration, message, stack trace, retries, run id, timestamp. Attachments, source format and phase (setup/call/teardown) are kept too.
- **Triage**:
  - Failures are clustered by a normalised signature, with numbers, hex, UUIDs, paths, URLs, timestamps and line numbers removed.
  - Each cluster gets a category: assertion, timeout, element not found / locator, network, environment/config, infra/OOM, setup/teardown, or unclassified.
  - Each cluster gets a likely owner (product, test or infra) and suggested next steps.
  - Clusters are ranked by impact.
- **Flaky detection**: across runs from the inputs plus an optional local SQLite history. A test is flaky when any of these is true:
  - it passed only after a retry (Playwright `flaky` is honoured);
  - it both passed and failed on the same commit and config;
  - it flipped between pass and fail at least 3 times at a rate at or above `--flip-threshold` (default 0.3).

  Each test gets a score from 0 to 1. A quarantine list is written out.
- **Reports**: self-contained HTML (inline CSS and SVG, no external requests), JSON and Markdown. RunSense never posts anything.
- **CI gate**: `runsense gate` exits 0 (pass), 1 (gate failed) or 2 (usage or parse error).
- **MCP server**: built on the official MCP Python SDK (`mcp` 2.x, stdio transport). Tools: `analyze_results`, `list_clusters`, `get_flaky_tests`, `gate_check`, `render_markdown`, `explain_failure`.
- **Upload page**: `runsense serve` opens a page where you drop result files and get the HTML report back. The same page runs as a static site on GitHub Pages, pointed at a RunSense server. See [Upload page](#upload-page).
- **Optional AI summary**: with a Claude API key, each report also gets a short summary written by Claude. See [Bring your own Claude key](#bring-your-own-claude-key).

A sample report built from the fixtures is in [`examples/report.html`](examples/report.html), with [`report.md`](examples/report.md) and [`report.json`](examples/report.json) alongside it.

## Bring your own Claude key

The rules (clusters, categories, owners, next steps, flaky scores, gate) never need AI. The AI summary is extra, and it is paid for by whoever owns the key:

- **Upload page (hosted or `runsense serve`)**: open "Your Claude API key" on the page, paste a key from https://platform.claude.com/settings/keys and choose Save key. Without "Remember on this device" the key is kept in `sessionStorage` (gone when the tab closes); with it, in `localStorage`. Remove key deletes it. The key is sent only with your own analysis requests, in the `X-Anthropic-Key` header, never in a URL.
- **Server side**: `/api/analyze` builds a Claude client from that header for that one request and drops it. The key is never stored, logged or sent back; AI errors are reported by type only (for example "Claude did not accept this API key"). Without the header the server returns the rule-based report, labelled "Template mode" on the page.
- **The server's own key**: a hosted server ignores `ANTHROPIC_API_KEY` unless you set `USE_SERVER_KEY=1`, so a public demo never spends its owner's money. Leave it off on anything public.
- **CLI**: `runsense analyze --llm-summary` reads `ANTHROPIC_API_KEY` from your environment, on your own machine.
- **Billing**: every summary is billed to the Anthropic account of the key that was used. The model is `claude-opus-5-5` unless `RUNSENSE_LLM_MODEL` says otherwise.
- **What is sent to Claude**: counts, cluster signatures and categories, test ids and flaky test ids, after masking tokens, key=value secrets, JWTs, API-key-shaped strings and e-mail addresses. Never stack traces or attachments.

## Run locally

Python 3.11 or newer.

Linux / macOS:

```bash
git clone https://github.com/SurathDurgaprasad/runsense
cd runsense
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pip install -e ".[llm]"   # optional: AI summaries
.venv/bin/runsense serve                     # upload page on http://127.0.0.1:8765
```

Windows (PowerShell):

```powershell
git clone https://github.com/SurathDurgaprasad/runsense
cd runsense
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pip install -e ".[llm]"   # optional
.venv\Scripts\runsense serve
```

Everything installs into `.venv` inside the project folder. Dependencies: `mcp` (runtime, used by the MCP server); `pytest` and `pyyaml` (dev); `anthropic` (optional). The upload page and the demo site builder use the standard library only. The XML parser is the standard library's `xml.etree` (expat). It rejects external entities, and current expat versions limit entity expansion.

The demo site (landing page, sample report, upload page):

```bash
python3 demo/build_demo.py          # writes demo/site/
python3 -m http.server -d demo/site 8000   # open http://localhost:8000
```

## Run the tests

```bash
.venv/bin/python -m pytest -q
# or, without installing (pytest, mcp and PyYAML present):
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider
```

The suite makes no network calls. See [TESTING.md](TESTING.md).

## Usage

```bash
# Analyse results: files, directories (recursive) and globs can be mixed.
# Directories and globs pick up .xml/.json/.csv and LogFile.txt only.
runsense analyze --results "fixtures/runs" --html out/report.html --json out/report.json --md out/report.md

# Store runs in local history (SQLite, default .runsense/history.db)
runsense ingest --results "fixtures/runs/ci-104*" fixtures/runs/eggplant --db .runsense/history.db

# Write a baseline of currently failing tests (optionally with the quarantine list)
runsense baseline --results fixtures/runs/ci-1045 --output baseline.json --db .runsense/history.db --with-quarantine

# CI gate
runsense gate --results "results/**/*.xml" "results/playwright.json" --max-new-failures 0 --ignore-flaky --baseline baseline.json --db .runsense/history.db

# Flakiness scores and quarantine list (.json with details, or .txt with one test id per line)
runsense flaky --results fixtures/runs --output quarantine.txt --min-score 0.2
```

Common options:
- `--run-id`, `--commit`, `--branch` and `--config` override the metadata in the files.
- `--flip-threshold` sets the flip rate at which a test counts as flaky.
- `--quarantine-score` sets the minimum score for the quarantine list.
- `--llm-summary` adds an LLM-written summary to the reports.

`python -m runsense ...` works the same as the `runsense` command.

### What counts as "new"

The current state is the latest result of each test across the input runs. A failing test is **known** in either of these cases:
- it is in the baseline (matched by test id or by signature);
- it failed with the **same signature** in an earlier run, from the inputs or from the history db.

Every other failing test is **new**. A test that failed before for a different reason counts as a new failure mode. Quarantined tests (from the baseline) never block the gate. Flaky tests block it unless you pass `--ignore-flaky`.

### Gate exit codes

| Code | Meaning |
|---|---|
| 0 | Gate passed: new failures <= `--max-new-failures` |
| 1 | Gate failed |
| 2 | Usage error, unreadable or unknown results file, no files matched, bad baseline |

### Run metadata

Results from different tools are joined into one CI run by run id. runsense reads these keys:
- `runsense.run_id`, `runsense.commit`, `runsense.branch`, `runsense.config`
- or the plain names: `run_id`, `commit`, `branch`, `config`

They are read from JUnit `<property>` elements, Playwright `config.metadata`, pytest-json-report `environment`, and the Eggplant `RunID` column. Files without a run id that are passed in one invocation are treated as one run, for example sharded JUnit files. CLI flags override the file values.

## GitHub Actions example (text only, not installed anywhere)

```yaml
# .github/workflows/tests.yml (excerpt)
- name: Run tests
  run: |
    pytest --junitxml=results/api.xml || true
    npx playwright test --reporter=json > results/playwright.json || true
- name: Restore runsense history
  uses: actions/cache@v4
  with:
    path: .runsense
    key: runsense-${{ github.ref_name }}-${{ github.run_id }}
    restore-keys: runsense-${{ github.ref_name }}-
- name: Triage and gate
  run: |
    pip install ./tools/runsense
    runsense gate --results results --commit "${{ github.sha }}" --run-id "gh-${{ github.run_id }}" \
      --baseline .runsense/baseline.json --db .runsense/history.db \
      --max-new-failures 0 --ignore-flaky --html runsense-report.html --md runsense-comment.md
- name: Remember this run
  if: always()
  run: runsense ingest --results results --commit "${{ github.sha }}" --run-id "gh-${{ github.run_id }}" --db .runsense/history.db
- uses: actions/upload-artifact@v4
  if: always()
  with: { name: runsense-report, path: "runsense-report.html" }
# Posting runsense-comment.md to the PR is left to your own step (runsense never posts).
```

## Upload page

```bash
runsense serve                       # http://127.0.0.1:8765 ; --host/--port, or env PORT
docker build -t runsense . && docker run -p 7860:7860 runsense   # http://127.0.0.1:7860
```

Drop result files from one or more runs on the page and the HTML report comes back. Each file is one run, unless several files carry the same run id in their metadata (sharded results of one CI job): those are joined as the CLI joins them. Runs are ordered by the time stored in them; a file without one counts as run in upload order. Uploads are parsed in a temporary folder that is deleted before the answer is sent, and nothing is logged.

Endpoints: `GET /` the page (works without JavaScript, in template mode), `POST /api/analyze` multipart files plus an optional `X-Anthropic-Key` header, answering the HTML report with `X-RunSense-Mode: ai|template` (and `X-RunSense-Note` when the AI summary could not be added), `GET /healthz` answers `ok`. CORS allows `https://surathdurgaprasad.github.io`, `http://localhost` and `http://127.0.0.1` on any port, plus origins in `RUNSENSE_CORS_ORIGINS`.

Limits: 30 files, `RUNSENSE_MAX_UPLOAD_MB` in total (default 20), `RUNSENSE_RATE_LIMIT` analyses per client per hour (default 20, in memory, so per instance). The page has no login. It shows the analysis of the uploaded runs only; it has no baseline or history db.

### Front end on a static host

`demo/site/upload.html` is the same page as `runsense serve` shows. Its settings are in `static/config.js`:

```js
window.RUNSENSE_CONFIG = { apiBase: "https://runsense.onrender.com" };
```

Empty `apiBase` on a static host means no server: the page says so and points to the sample report and the run-it-yourself steps. Served by `runsense serve`, empty means the same origin. Edit `src/runsense/static/config.js` before building, or `demo/site/static/config.js` after.

## Deploy for free

- **Front end on GitHub Pages**: `.github/workflows/pages.yml` builds `demo/site` with `python demo/build_demo.py` and publishes it on every push to `main` (or by hand). The deploy step is skipped while the repository is private. In the repository settings, set Pages > Source to "GitHub Actions".
- **Backend on Render** (free web service, Docker, no card): see [Deploy the backend free on Render](#deploy-the-backend-free-on-render) below.

Details and trade-offs: [HOSTING.md](HOSTING.md).

## Deploy the backend free on Render

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/SurathDurgaprasad/runsense)

`render.yaml` (a Render Blueprint) describes one free web service built from the `Dockerfile`, with the health check on `/healthz` and `USE_SERVER_KEY` set to `"0"`. It holds no secrets; visitors bring their own Claude key.

1. Sign up at [render.com](https://render.com) with your GitHub account. No payment card is needed.
2. Press the button above, or in the Render dashboard choose **New > Blueprint**.
3. Pick this repository (`SurathDurgaprasad/runsense`) and press **Apply**. Render builds the image and starts the service. Every push to `main` redeploys it.
4. Check that `https://runsense.onrender.com/healthz` answers `ok` (Render shows the real address on the service page; it gets a suffix if the name is taken).

What the free plan means, in plain words:

- **750 free hours a month** per workspace, shared by all your free services. A sleeping service uses none.
- **It sleeps after 15 minutes without traffic.** The next visitor waits about a minute while it wakes.
- **No disk that lasts.** Files are lost on every restart, redeploy or sleep. RunSense stores nothing, and its rate limit (in memory) starts again after each wake.
- **512 MB of memory and 0.1 CPU.** Enough for the upload page; large uploads take a few seconds longer.
- **When the hours run out, Render suspends free services** until the next month, if no payment method is on the account. **Don't add a payment method if you want it to stay free.**

Point the GitHub Pages front end at it: set `apiBase` in `src/runsense/static/config.js` to the service address and push to `main` (or re-run the "Pages" workflow by hand):

```js
window.RUNSENSE_CONFIG = { apiBase: "https://runsense.onrender.com" };
```

CORS already allows `https://surathdurgaprasad.github.io`; for a fork on another Pages address, add it to `RUNSENSE_CORS_ORIGINS` in the service's environment on Render.

## MCP server

Start it with `runsense-mcp` or `python -m runsense.mcp_server`. It uses the stdio transport and reads local paths only.

| Tool | Arguments | Returns |
|---|---|---|
| `analyze_results` | `paths`, `baseline?`, `db?`, `flip_threshold?` | summary, top 5 clusters, new/known failures, flaky test ids |
| `list_clusters` | `paths`, `limit?`, `category?`, `baseline?`, `db?` | clusters ranked by impact, with a sample message and stack trace |
| `get_flaky_tests` | `paths?`, `db?`, `min_score?`, `flip_threshold?` | flakiness details and the quarantine list |
| `gate_check` | `paths`, `max_new_failures?`, `ignore_flaky?`, `baseline?`, `db?` | gate result (`passed`, `exit_code`, `blocking`, `ignored`) |
| `render_markdown` | `paths`, `baseline?`, `db?`, `max_new_failures?`, `ignore_flaky?` | Markdown report text |
| `explain_failure` | `message`, `stack_trace?` | signature, category, likely owner and next steps for one failure |

Bad input, such as no matching files, an unreadable file or a bad baseline, comes back as a tool error with a readable message.

Sample MCP client config, for example for Claude Desktop or Claude Code. Adjust the paths; this project does not edit your own config:

```json
{
  "mcpServers": {
    "runsense": {
      "command": "C:\\path\\to\\runsense\\.venv\\Scripts\\python.exe",
      "args": ["-m", "runsense.mcp_server"],
      "env": { "RUNSENSE_DB": "C:\\path\\to\\runsense\\.runsense\\history.db" }
    }
  }
}
```

On Linux/macOS the command is `/path/to/runsense/.venv/bin/python` (or the `runsense-mcp` entry point).

## Environment variables

Copy `.env.example`. RunSense reads variables from the process environment only; it does not load `.env` files itself.

| Variable | Used for |
|---|---|
| `ANTHROPIC_API_KEY` | Optional, CLI only. Enables `--llm-summary`. Without it, runsense prints a warning and carries on. The upload page ignores it unless `USE_SERVER_KEY=1`. |
| `USE_SERVER_KEY` | Optional. `1` lets the upload page use `ANTHROPIC_API_KEY` for visitors without a key. Off by default; keep it off on a public server. |
| `RUNSENSE_LLM_MODEL` | Optional. Model for the summary (default `claude-opus-5-5`). |
| `RUNSENSE_DB` | Optional. Default history db for `analyze`/`gate`/`flaky`/`baseline` (and `ingest`, which otherwise uses `.runsense/history.db`). |
| `PORT` | Optional. Port for `runsense serve` (default 8765; 7860 in the Docker image). Hosting platforms set it (Render sets 10000). |
| `RUNSENSE_MAX_UPLOAD_MB` | Optional. Upload size limit in MB (default 20). |
| `RUNSENSE_RATE_LIMIT` | Optional. Analyses per client per hour (default 20). |
| `RUNSENSE_CORS_ORIGINS` | Optional. Extra origins, comma separated, allowed to call `/api/analyze`. |

No secrets are hardcoded. The summary is behind a `Summarizer` interface (`runsense/llm.py`), and the tests use a fake client, so they make no network calls.

## Eggplant format (assumed)

Real Eggplant Functional / DAI result layouts differ by version and configuration. runsense supports this documented layout; adapt your export to it if yours differs:

```
<Suite>.suite/Results/<Script>/RunHistory.csv
<Suite>.suite/Results/<Script>/<YYYYMMDD_HHMMSS>/LogFile.txt
```

`RunHistory.csv` has one row per execution of the script:

```
RunDate,Status,Duration,Errors,Warnings,Exceptions,LogFile[,RunID]
2026-12-19 10:15:03 +0000,Failure,00:01:12,1,0,0,20261219_101503/LogFile.txt
```

- `Status` is `Success`, `Failure` or `Error`. Any other value is treated as an error.
- `Duration` is `HH:MM:SS` or seconds.
- `LogFile` is relative to the CSV.
- `RunID` is an optional runsense extension that joins the row to a CI run id. Without it, the id is `eggplant-<suite>-<timestamp>`.

`LogFile.txt` is tab-separated, with the columns `timestamp`, `event`, `argument` and `details`. The events runsense uses:
- `START`, with details `Running <Script>.script (suite <Suite>)`
- `Error`, `Exception`, `Failure`, `Success`, `Warning`
- `END`, with details `Duration HH:MM:SS`

The message comes from the first `Error` line, or from the first `Exception` line when the script was aborted by an exception. The "stack trace" is the list of problem lines. The test id is `<Suite>/<Script>`. When a directory is loaded, LogFile.txt files under a script folder that has a RunHistory.csv are not loaded again on their own.

## Project structure

```
src/runsense/
  model.py         TestResult / Run / Status: the normalised model
  parsers/         junit.py, playwright.py, pytest_json.py, eggplant.py, common.py; detect_format + parse_file
  loader.py        path/glob/directory expansion, merging files into runs by run id
  signature.py     message normalisation -> clustering signature
  categorize.py    category rules, likely owner, next steps
  flaky.py         flakiness scoring + quarantine list
  history.py       SQLite history store (runs + results)
  baseline.py      known-failure / quarantine baseline file
  analysis.py      pipeline: current snapshot, clusters, new vs known, flaky, trends
  gate.py          gate evaluation + exit codes
  report/          html.py (single file, inline CSS/SVG), markdown.py, JSON in __init__.py
  llm.py           optional Summarizer (Anthropic SDK, injectable client, per-request key)
  cli.py           argparse CLI (analyze, gate, ingest, flaky, baseline, serve)
  mcp_server.py    MCPServer (stdio) tools
  web.py           upload page and /api/analyze (standard library http.server)
  static/          upload.html, config.js, byok.js (key panel), upload.js
demo/              landing.html + build_demo.py -> demo/site/ (landing, sample report, upload page)
render.yaml        Render Blueprint: the free web service for the upload page and API
.github/workflows/ tests.yml, pages.yml
Dockerfile         upload page image for Render or any container host
scripts/generate_fixtures.py   deterministic multi-run fixture generator
fixtures/parsers/  hand-written fixtures per format/variant
fixtures/runs/     6 CI runs (ci-1041..ci-1046) x 4 formats, with flaky, regression, outage cases
```

Data flow: parsers produce `Run`s. The loader merges them by run id. `analyze()` combines them with the history db and the baseline, which gives an `Analysis`. The gate, the renderers, the CLI and the MCP tools all consume that `Analysis`.

Clustering detail: the signature is the first meaningful line of the message (or of the stack trace when the message is empty), normalised. The cluster category comes from the cluster's first member. Impact = 3 x tests + runs it appeared in + 5 if new + a category weight (infra, environment and setup score higher because they block many tests).

## Contributing

Bug reports, new parser variants and better triage rules are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md). Rules grow best from real failures that land in "Unclassified": an anonymised message and the category you expected make a good issue.

## Licence

MIT. See [LICENSE](LICENSE).
