# Hosting RunSense for free

Everything here uses free tiers that need no payment card: GitHub Pages for the static front
end and a Hugging Face Space (CPU basic) for the analysis server. Nothing in this repository
creates accounts or deploys by itself; the workflows run only in your own GitHub repository,
with your own settings.

## What runs where

| Piece | Where | Needs |
|---|---|---|
| Landing page, sample report, upload page (`demo/site`) | GitHub Pages | nothing (static files) |
| Analysis server (`runsense serve`: `/api/analyze`, `/healthz`) | Hugging Face Space, Docker SDK | nothing: no database, no secrets |
| CLI, CI gate, MCP server | your machine or your CI | Python 3.11+ |

The server keeps nothing: uploads are parsed in a temporary folder and deleted before the answer
is sent. AI summaries use the visitor's own Claude key from the `X-Anthropic-Key` header, for that
request only. The server's own `ANTHROPIC_API_KEY` is ignored unless `USE_SERVER_KEY=1`; leave
that off on a public Space, or every visitor's summary is billed to you.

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
window.RUNSENSE_CONFIG = { apiBase: "https://<owner>-<space-name>.hf.space" };
```

## Backend: Hugging Face Space

The `Dockerfile` follows the Spaces Docker SDK: it runs as a non-root user with uid 1000,
listens on `${PORT:-7860}`, installs the `anthropic` SDK for bring-your-own-key summaries, and
contains no secrets. `hf-space/README.md` holds the Space settings (front matter) and becomes the
Space's README when deployed.

1. On Hugging Face, create a new Space with the Docker SDK and the free "CPU basic" hardware.
2. Create a Hugging Face access token with write access.
3. In the GitHub repository: Settings > Secrets and variables > Actions. Add the secret
   `HF_TOKEN` (the token) and the variable `HF_SPACE` (for example `your-name/runsense`).
4. Run the "Deploy to Hugging Face Space" workflow. It pushes the repository, with
   `hf-space/README.md` as `README.md`, to the Space, which builds and starts the image. If the
   secret or the variable is missing, the workflow stops with a notice and deploys nothing.
5. Check `https://<owner>-<space-name>.hf.space/healthz` answers `ok`, then set `apiBase` as
   above.

CORS: `/api/analyze` answers `https://surathdurgaprasad.github.io` (this repository's Pages
origin) and `http://localhost` / `http://127.0.0.1` on any port. If your fork's Pages origin
differs, add it to the Space's variable `RUNSENSE_CORS_ORIGINS` (comma separated).

Trade-offs of the free Space: it sleeps after a period without traffic, so the first request
after a pause is slow. The rate limit (`RUNSENSE_RATE_LIMIT`, default 20 analyses per client
per hour) is in memory, so it resets on restart. The page has no login: anyone with the address
can use it, which is why it stores nothing.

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
- `tests/test_hosting.py` checks the Dockerfile command parses with the CLI, the Space front
  matter, the workflows, that no paid-hosting config is left, that the site builds with every
  local link present, and that the front-end scripts parse with `node --check`.
- Not run here: `docker build`, a Pages deploy and a Space deploy (no Docker, no accounts).
