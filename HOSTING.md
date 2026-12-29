# RunSense hosting and go-live

Adapted from the cloud build's notes (Dec 26-27, 2026). Nothing here has been created: every
account is opened by Surath, and every secret is typed by Surath into the hosting dashboard.

## What can be hosted today

The **upload UI** (`runsense serve`): a page where someone drops result files and gets the HTML
report back. It keeps nothing (uploads are parsed in a temporary folder and deleted), has a
per-client hourly limit and an upload size cap, and answers `GET /healthz`. It needs no database
and no secrets.

The CLI, the CI gate and the MCP server run on the user's own machine or CI; they are not hosted.

## Option A (recommended for a first demo): Render, free plan

`render.yaml` is a Render Blueprint for the `Dockerfile`:

1. Open a Render account and connect this GitHub repository.
2. New > Blueprint, pick the repository and the branch to deploy. Render builds the image and
   starts `runsense serve --host 0.0.0.0` on its `$PORT`, with `/healthz` as the health check.
3. Optional settings (already in the Blueprint): `RUNSENSE_MAX_UPLOAD_MB` (default 20),
   `RUNSENSE_RATE_LIMIT` analyses per client per hour (default 20).

Trade-offs: free instances sleep when idle, so the first request after a pause is slow. The rate
limit is in memory, so it resets on restart and is per instance. The page has no login; anyone
with the address can use it.

## Option B: any container host or a small VM

```bash
docker build -t runsense .
docker run -p 8765:8765 -e RUNSENSE_RATE_LIMIT=20 runsense
```

Put it behind one reverse proxy with TLS. For the rate limit the handler uses the last
`X-Forwarded-For` hop (the address that proxy saw), so with two proxies in a row (for example
Cloudflare in front of Render) every visitor would share the outer proxy's key; check this
before adding a second proxy.

## Landing page

`python demo/build_demo.py` writes `demo/site/` (index.html and the sample report). Upload that
folder to any static host (for example Cloudflare Pages). Replace the "Proposed plans" wording
and add terms, privacy and contact pages first.

## Not built yet (for the paid plans on the landing page)

1. Name check: "RunSense" is a working name; check trademarks and the domain before branding.
2. Accounts, a database for hosted run history (Postgres/Supabase), object storage for uploads,
   and an ingest API so CI can push results with a per-project token.
3. Pro integrations: Slack/Teams/email morning summary, GitHub/GitLab PR comment posting.
4. Payments: Razorpay subscriptions for the ₹799 and ₹3,999 plans, GST invoicing.
5. AI cost control: a per-plan cap on LLM summaries; cache by signature.
6. Privacy: test output can contain customer data. Publish a retention policy, keep the
   rules-only mode as the default, keep prompt redaction on.
7. Real-world tuning on a few real suites (Surefire, Cypress via JUnit, Robot via xUnit), growing
   the rules from what lands in "Unclassified".

## What was checked here (Dec 29, 2026, Linux, Python 3.13)

- The upload UI's test starts the real server on localhost and exercises `/healthz`, the form,
  an upload, an unreadable upload and the rate limit.
- `tests/test_hosting.py` checks the Docker command parses with the CLI and the Blueprint's
  settings exist in `web.py`.
- Not run here: `docker build` and a Render deploy (no Docker, no account).
