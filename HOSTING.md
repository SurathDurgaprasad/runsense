# Hosting RunSense for free

Everything here uses free tiers that need no payment card: GitHub Pages for the static front
end and a Render free web service for the analysis server. Nothing in this repository
creates accounts or deploys by itself; the Pages workflow runs only in your own GitHub repository,
and Render deploys only after you apply the Blueprint in your own Render account.

## What runs where

| Piece | Where | Needs |
|---|---|---|
| Landing page, sample report, upload page (`demo/site`) | GitHub Pages | nothing (static files) |
| Analysis server (`runsense serve`: `/api/analyze`, `/healthz`) | Render free web service (Docker, `render.yaml`) | nothing: no database, no secrets |
| CLI, CI gate, MCP server | your machine or your CI | Python 3.11+ |

The server keeps nothing: uploads are parsed in a temporary folder and deleted before the answer
is sent. AI summaries use the visitor's own Claude key from the `X-Anthropic-Key` header, for that
request only. The server's own `ANTHROPIC_API_KEY` is ignored unless `USE_SERVER_KEY=1`; leave
that off on a public server (`render.yaml` sets it to `"0"`), or every visitor's summary is billed to you.

## Front end: GitHub Pages

`.github/workflows/pages.yml` runs `python demo/build_demo.py demo/site` (standard library only)
and publishes `demo/site` on every push to `main`, or when run by hand.

1. Make the repository public (Pages on a private repository needs a paid GitHub plan; the
   deploy job is skipped while the repository is private, so the workflow stays green).
2. Settings > Pages > Build and deployment > Source: "GitHub Actions".
3. Push to `main` or run the "Pages" workflow. The site appears at
   `https://<user>.github.io/runsense/`. All links in the site are relative, so the
   `/runsense/` path works.

Without a server the upload page says that no analysis server is connected and points to the
sample report and the run-it-yourself steps. To connect one, set `apiBase` in
`src/runsense/static/config.js` (it is copied into the site) and push:

```js
window.RUNSENSE_CONFIG = { apiBase: "https://runsense.onrender.com" };
```

## Backend: Render free web service

The backend runs on Render's free plan, which builds and runs a Docker image at no cost and with
no card. `render.yaml` is a Render Blueprint:
one web service, `runtime: docker`, `plan: free`, built from `./Dockerfile`, health check
`/healthz`, redeployed on every commit to `main`, with `USE_SERVER_KEY="0"` and
`RUNSENSE_RATE_LIMIT="20"`. It holds no secrets. The `Dockerfile` runs as a non-root user (uid
1000), listens on `${PORT:-7860}` (Render sets `PORT`, usually 10000), and installs the
`anthropic` SDK for bring-your-own-key summaries.

1. Sign up at render.com with GitHub. No payment card is needed.
2. Press the "Deploy to Render" button in the README, or choose New > Blueprint in the dashboard.
3. Pick this repository and press Apply. Render builds the image and starts the service.
4. Check `https://runsense.onrender.com/healthz` answers `ok` (the service page shows the real
   address; Render adds a suffix if the name is taken), then set `apiBase` as above and push to
   `main`, or re-run the "Pages" workflow.

CORS: `/api/analyze` answers `https://surathdurgaprasad.github.io` (this repository's Pages
origin) and `http://localhost` / `http://127.0.0.1` on any port. If your fork's Pages origin
differs, add it to the service's environment variable `RUNSENSE_CORS_ORIGINS` (comma separated)
on Render.

Trade-offs of the free plan: 750 free instance hours a month per workspace, shared by all free
services (a sleeping service uses none). The service sleeps after 15 minutes without traffic and
takes about a minute to wake. There is no lasting disk: files are lost on restart, redeploy or
sleep, which is fine because RunSense stores nothing, but the in-memory rate limit
(`RUNSENSE_RATE_LIMIT`, default 20 analyses per client per hour) starts again each time. 512 MB of
memory and 0.1 CPU. If no payment method is on the account, Render suspends free services when the
hours run out instead of charging; don't add one if you want it to stay free. The page has no
login: anyone with the address can use it, which is why it stores nothing. Render sits in front
as one proxy, so the rate limit's last `X-Forwarded-For` hop is the visitor's address.

## Any other container host or a small VM

```bash
docker build -t runsense .
docker run -p 7860:7860 -e RUNSENSE_RATE_LIMIT=20 runsense
```

Put it behind one reverse proxy with TLS. For the rate limit the handler uses the last
`X-Forwarded-For` hop (the address that proxy saw), so with two proxies in a row every visitor
would share the outer proxy's key; check this before adding a second proxy.

## Privacy notes

Test output can contain customer data or secrets. The page asks people to remove them before
uploading, nothing is stored, and the AI prompt is redacted (tokens, key=value secrets, JWTs,
API-key-shaped strings, e-mail addresses) and never includes stack traces or attachments.

## What was checked here (Dec 29, 2026, Linux, Python 3.13)

- The upload page's tests start the real server on localhost and exercise `/healthz`, the page,
  uploads through `/` and `/api/analyze`, the key header (used, absent, malformed, rejected by
  Claude), CORS preflight, the static scripts and the rate limit, with a fake Claude client.
- `tests/test_hosting.py` checks the Dockerfile command parses with the CLI, the
  `render.yaml` Blueprint (free plan, no secrets), the workflows, that no paid-hosting config is
  left, that the site builds with every local link present, and that the front-end scripts parse with `node --check`.
- Not run here: `docker build`, a Pages deploy and a Render deploy (no Docker, no accounts).
