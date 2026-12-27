# RunSense

Test-failure triage for automation engineers. RunSense reads CI test results, groups every
failure by its real cause, separates flaky tests and environment outages from regressions,
and suggests the next action. It writes an HTML report, a Markdown standup note and JSON.

Product idea: "AI Micro-SaaS for Test Engineers", proposed at ₹799 per engineer per month.
Status: working MVP with synthetic demo data. Not deployed, no accounts, no payments.

## What works today

| Area | Details |
|---|---|
| Formats | JUnit/xUnit XML, Playwright JSON reporter (retries folded in), pytest-json-report, Eggplant Functional `LogFile.txt` |
| Grouping | Error messages are normalised (numbers, durations, IDs, IPs, paths, URLs masked; locators kept) and hashed into a signature |
| History | Per-test pass/fail history across runs: flaky (flips or pass-on-retry), new failures (regressions), still failing |
| Outages | Many tests failing the same environmental way in one run become an incident and don't count as flaky |
| Diagnosis | Ordered rule set: auth, 5xx, network, environment/config, image match, locator, timeout, test data, code defect, assertion. Each has a cause, a fix and a confidence, plus the identifying subject (locator, image, env var, host, compared values) |
| AI triage (optional) | One structured-output Claude call per top cause; evidence redacted first; any failure falls back to the rules |
| Outputs | Self-contained `report.html`, `standup.md`, `analysis.json` |
| Entry points | CLI with CI gate (`--fail-on-new` exits 3), stdlib upload UI, MCP server (stdio) |
| Tests | 62 pytest tests (`python -m pytest`) |

## Quick start

```bash
pip install .                       # Python 3.10+, only dependency is Jinja2
python samples/generate_samples.py samples/runs
runsense analyze samples/runs/nightly-* --out samples/report --title "BazaarLane nightly"
```

Each argument is one run, oldest first: a folder (every result file inside belongs to that
run) or a single file.

### CI gate

```bash
runsense analyze runs/prev runs/current --out triage --fail-on-new   # exit 3 on new failures
```

### Upload UI

```bash
runsense serve --port 8765          # or: docker build -t runsense . && docker run -p 8765:8765 runsense
```

Each uploaded file is one run, in upload order. Limits: 30 files, 50 MB. It has no login, so
run it on localhost or behind your own auth.

### MCP server

```json
{ "mcpServers": { "runsense": { "command": "runsense", "args": ["mcp"] } } }
```

Tools: `analyse_test_results(paths, max_clusters)` and `explain_failure(message)`. It reads
the paths you pass on the machine where it runs. Built with the `mcp` 2.x SDK (`MCPServer`).

### AI triage (optional)

```bash
pip install ".[ai]"
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
runsense analyze runs/* --ai
```

Defaults: model `claude-opus-5-6` (`RUNSENSE_MODEL`), effort `medium` (`RUNSENSE_EFFORT`),
up to 8 causes per run, server-side refusal fallbacks on (`fallbacks="default"`), JSON schema
output. Claude Opus 5.6 needs 30-day data retention on the API account; under zero data
retention set `RUNSENSE_MODEL=claude-opus-5-5`. The prompt and schema are in `runsense/llm.py`.
Tokens, keys, cookies and emails are redacted before evidence is sent. The AI path is
unit-tested with a fake client only; it has not been run against the live API yet.

## Layout

```
runsense/
  model.py        TestResult, Status
  parsers.py      format detection and the four parsers
  signature.py    message normalisation and signatures
  causes.py       rule-based diagnosis and subject extraction
  analysis.py     clusters, history, flaky, new, persistent, incidents, ranking
  llm.py          optional Claude refinement (prompt, schema, redaction)
  report.py       HTML / Markdown / JSON
  templates/      report.html.j2
  cli.py web.py mcp_server.py
samples/generate_samples.py   synthetic BazaarLane nightly runs (fictional store)
samples/report/               sample output
demo/                         landing page builder (python demo/build_demo.py samples/report demo/site)
tests/                        pytest suite and fixtures
```

## Going live: what's needed

1. Name check: "RunSense" is a working name; check trademarks and the domain before branding.
2. Hosting: the upload UI runs as-is in a container. A paid tier needs accounts, a database for
   run history (Postgres/Supabase), object storage for uploads, and an ingest API so CI can push
   results (`curl -F files=@junit.xml https://.../api/runs` with a per-project token).
3. Integrations for Pro: Slack/Teams/email standup, GitHub/GitLab PR comment, CI plugins.
4. Payments: Razorpay subscriptions for ₹799 and ₹3,999 plans, GST invoicing.
5. AI cost control: per-plan cap on AI-triaged causes per run; cache results by signature.
6. Privacy: test output can contain customer data. Publish a retention policy, offer
   rules-only mode, keep redaction on.
7. Real-world tuning: run on a few real suites (Surefire, Cypress via JUnit, Robot via xUnit)
   and grow the rule set from what lands in "Needs a human look".
