"""Upload UI on the standard library (no framework). For local or single-tenant use.

``runsense serve`` shows a form. POST / with multipart files returns the HTML report for
them. Each uploaded file is one run, unless files carry the same run id in their metadata
(sharded results of one CI job), which are merged as the CLI does. Runs are ordered by the
time stored in them; a file without one counts as run in upload order. Uploads are parsed
in a temporary folder that is deleted before the response is sent; nothing is stored.

GET /healthz answers ``ok`` for a hosting platform's health check.

Bring your own key: POST /api/analyze takes the same upload plus an optional
``X-Anthropic-Key`` header. With it, the report gets a short summary written by Claude,
billed to the visitor's own Anthropic account. The key is used for that one request and
dropped: it is never stored, logged or sent back. Without it the report is the
rule-based one ("template mode"). The server's own ANTHROPIC_API_KEY is ignored here
unless USE_SERVER_KEY=1, so a public demo never spends its owner's money. CORS allows
the GitHub Pages front end and localhost (more origins with RUNSENSE_CORS_ORIGINS).
"""

from __future__ import annotations

import html
import json
import os
import re
import tempfile
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.parser import BytesParser
from email.policy import default as default_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .analysis import analyze
from .llm import AnthropicSummarizer, LLMUnavailable
from .loader import merge_runs
from .parsers import parse_file
from .report import render_html

MAX_UPLOAD = int(os.environ.get("RUNSENSE_MAX_UPLOAD_MB", "20")) * 1024 * 1024
MAX_FILES = 30
RATE_LIMIT = int(os.environ.get("RUNSENSE_RATE_LIMIT", "20"))  # analyses per client per hour

KEY_HEADER = "X-Anthropic-Key"
API_PATH = "/api/analyze"
STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_FILES = {"config.js", "byok.js", "upload.js"}
PAGES_ORIGIN = "https://surathdurgaprasad.github.io"
_LOCAL_ORIGIN = re.compile(r"^http://(localhost|127\.0\.0\.1|\[::1\])(:\d{1,5})?$")
_KEY_SHAPE = re.compile(r"^[\x21-\x7e]{20,300}$")  # printable ASCII, no spaces


class BadKey(ValueError):
    """The X-Anthropic-Key header is not shaped like an API key. The message never holds the key."""


def allowed_origin(origin: str) -> bool:
    """CORS: the GitHub Pages front end, localhost, and any origin listed in RUNSENSE_CORS_ORIGINS."""
    if not origin:
        return False
    extra = {o.strip().rstrip("/") for o in os.environ.get("RUNSENSE_CORS_ORIGINS", "").split(",") if o.strip()}
    return origin == PAGES_ORIGIN or origin in extra or bool(_LOCAL_ORIGIN.match(origin))


def clean_key(raw: str | None) -> str | None:
    """The visitor's key from the header, or None when absent. Raises BadKey for junk."""
    key = (raw or "").strip()
    if not key:
        return None
    if not _KEY_SHAPE.match(key):
        raise BadKey("The Claude API key sent with this request is not complete. Paste it again, "
                     "or remove it to use template mode.")
    return key


def server_key_allowed() -> bool:
    """The hosted endpoints use the server's own ANTHROPIC_API_KEY only on explicit opt-in."""
    return os.environ.get("USE_SERVER_KEY", "").strip() == "1" and bool(os.environ.get("ANTHROPIC_API_KEY"))


def summarizer_for(key: str | None, factory=None):
    """A summarizer for this one request: the visitor's key, else the opted-in server key, else None."""
    factory = factory or AnthropicSummarizer
    if key:
        return factory(api_key=key, use_env_key=False, timeout=60, max_retries=1)
    if server_key_allowed():
        return factory(use_env_key=True, timeout=60, max_retries=1)
    return None


def ai_failure_note(exc: BaseException) -> str:
    """A plain reason for the visitor. Built from the error's type only, never its text, so a key
    or a response body cannot leak through it."""
    name = type(exc).__name__
    notes = {
        "AuthenticationError": "Claude did not accept this API key. Check the key, or remove it to use template mode.",
        "PermissionDeniedError": "This API key cannot use the model. Check the key's workspace in the Claude Console.",
        "RateLimitError": "Your Anthropic account is rate limited right now. Try again in a minute.",
        "APITimeoutError": "Claude took too long to answer. Try again.",
        "APIConnectionError": "Claude could not be reached from the server. Try again.",
        "LLMUnavailable": "AI summaries are not available on this server. The rule-based report is below.",
    }
    return notes.get(name, f"The AI summary failed ({name}). The rule-based report is below.")


class RateLimiter:
    """Sliding-window limit per client key. In memory: fine for one instance."""

    def __init__(self, limit: int, window_s: float = 3600):
        self.limit, self.window = limit, window_s
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self.lock:
            q = self.hits[key]
            while q and now - q[0] >= self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            if len(self.hits) > 10000:  # don't grow forever under scanning
                for k in [k for k, v in self.hits.items() if not v][:5000]:
                    del self.hits[k]
            return True


LIMITER = RateLimiter(RATE_LIMIT)


def client_key(forwarded_for: str, peer: str) -> str:
    """Who to rate-limit. Behind one proxy (Render, Fly, Cloud Run) the last X-Forwarded-For
    hop is the address that proxy saw. Earlier hops come from the client and can be made up,
    so using the first one would let anyone dodge the limit with a fake header."""
    hops = [h.strip() for h in forwarded_for.split(",") if h.strip()]
    return hops[-1] if hops else peer

# The upload page. The same file is the GitHub Pages upload page (demo/build_demo.py copies it).
# Without JavaScript the form posts to / in template mode; with it, static/upload.js posts to
# /api/analyze and adds the visitor's key header when they saved one.
FORM = (STATIC_DIR / "upload.html").read_text(encoding="utf-8").replace("{mb}", str(MAX_UPLOAD // (1024 * 1024)))


def parse_multipart(body: bytes, content_type: str) -> list[tuple[str, bytes]]:
    """(safe file name, bytes) for every uploaded file part, in order."""
    msg = BytesParser(policy=default_policy).parsebytes(
        b"Content-Type: " + content_type.encode() + b"\r\nMIME-Version: 1.0\r\n\r\n" + body)
    files = []
    for part in msg.iter_parts():
        name = part.get_filename()
        if not name:
            continue
        safe = re.sub(r"[^\w.\-]", "_", Path(name.replace("\\", "/")).name) or "upload"
        files.append((safe, part.get_payload(decode=True) or b""))
    return files


@dataclass
class UploadResult:
    report: str                                   # empty when no file could be read
    warnings: list[str] = field(default_factory=list)
    mode: str = "template"                        # "ai" when Claude wrote the summary
    note: str = ""                                # why the AI summary is missing, if it is


def analyse_uploads_full(files: list[tuple[str, bytes]], title: str = "Uploaded runs",
                         summarizer=None) -> UploadResult:
    """Parse, analyse and render the uploads. With a summarizer, add Claude's summary; if that
    fails, the rule-based report still comes back with a note saying why."""
    warnings: list[str] = []
    parsed = []
    files = files[:MAX_FILES]
    start = datetime.now(timezone.utc) - timedelta(minutes=len(files))
    with tempfile.TemporaryDirectory() as tmp:
        for i, (name, data) in enumerate(files, 1):
            # keep the original name: format detection looks at it (e.g. RunHistory.csv, LogFile.txt)
            folder = Path(tmp) / f"{i:02d}"
            folder.mkdir()
            path = folder / name
            path.write_bytes(data)
            try:
                runs = parse_file(path)
            except Exception as exc:  # malformed uploads must never crash the server
                warnings.append(f"{name}: {exc}")
                continue
            for run in runs:
                run.run_id = run.run_id or f"upload {i}: {Path(name).stem}"
                run.timestamp = run.timestamp or (start + timedelta(minutes=i)).isoformat()
                run.source = name
                parsed.append(run)
    runs = [r for r in merge_runs(parsed) if r.results]
    if not runs:
        return UploadResult("", warnings or ["No test results found in the uploaded files."])
    analysis = analyze(runs)
    mode, note = "template", ""
    if summarizer is not None:
        try:
            analysis.llm_summary = summarizer.summarize(analysis)
        except Exception as exc:  # the AI step is optional: never lose the report over it
            note = ai_failure_note(exc)
        else:
            if analysis.llm_summary:
                mode = "ai"
            else:
                note = "Claude returned no summary for these results. The rule-based report is below."
    report = render_html(analysis, title=title)
    if warnings:
        items = "".join(f"<li>{html.escape(w)}</li>" for w in warnings)
        skipped = (f'<div class="skipped" role="status">Skipped {len(warnings)} file(s) that could not be read:'
                   f'<ul>{items}</ul></div>')
        report = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + skipped, report, count=1)
    return UploadResult(report, warnings, mode, note)


def analyse_uploads(files: list[tuple[str, bytes]], title: str = "Uploaded runs") -> tuple[str, list[str]]:
    """Return (HTML report, warnings) in template mode. The report is empty when no file could be read."""
    result = analyse_uploads_full(files, title)
    return result.report, result.warnings


REPORT_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"
PAGE_CSP = ("default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'unsafe-inline'; "
            "img-src data:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


class Handler(BaseHTTPRequestHandler):
    server_version = "runsense"

    def _send(self, code: int, body: str | bytes, ctype: str = "text/html; charset=utf-8",
              csp: str = REPORT_CSP, headers: dict[str, str] | None = None):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", csp)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(data)

    def _client(self) -> str:
        return client_key(self.headers.get("X-Forwarded-For", ""), self.client_address[0])

    def _cors(self) -> dict[str, str]:
        origin = self.headers.get("Origin", "")
        if not allowed_origin(origin):
            return {}
        return {"Access-Control-Allow-Origin": origin, "Vary": "Origin",
                "Access-Control-Expose-Headers": "X-RunSense-Mode, X-RunSense-Note"}

    def _json(self, code: int, payload: dict):
        self._send(code, json.dumps(payload), "application/json; charset=utf-8", headers=self._cors())

    def _form(self, code: int, msg: str = ""):
        self._send(code, FORM.replace("{msg}", msg), csp=PAGE_CSP)

    def _path(self) -> str:
        return self.path.split("?", 1)[0]

    def do_OPTIONS(self):  # CORS preflight for the GitHub Pages front end
        headers = self._cors()
        if headers and self._path() == API_PATH:
            headers.update({"Access-Control-Allow-Methods": "POST, OPTIONS",
                            "Access-Control-Allow-Headers": f"Content-Type, {KEY_HEADER}",
                            "Access-Control-Max-Age": "600"})
        self._send(204, b"", "text/plain; charset=utf-8", headers=headers)

    def do_GET(self):
        path = self._path()
        if path.startswith("/healthz"):
            self._send(200, "ok", "text/plain; charset=utf-8")
        elif path.startswith("/static/") and path[len("/static/"):] in STATIC_FILES:
            data = (STATIC_DIR / path[len("/static/"):]).read_bytes()
            self._send(200, data, "text/javascript; charset=utf-8")
        elif path in ("/", "/index.html"):
            self._form(200)
        elif path == API_PATH:
            self._json(405, {"error": "Send result files with POST."})
        else:
            self._send(404, "Not found", "text/plain; charset=utf-8")

    def _read_upload(self) -> tuple[int, str, list[tuple[str, bytes]]]:
        """(status, error message, files). Status 200 means the files are there."""
        if not LIMITER.allow(self._client()):
            return 429, "You have reached the hourly limit. Try again in an hour, or run RunSense on your own machine.", []
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        ctype = self.headers.get("Content-Type", "")
        if length <= 0 or length > MAX_UPLOAD or "multipart/form-data" not in ctype:
            return (413 if length > MAX_UPLOAD else 400,
                    f"Choose result files under {MAX_UPLOAD // (1024 * 1024)} MB in total and try again.", [])
        return 200, "", parse_multipart(self.rfile.read(length), ctype)

    def _analyse(self, files) -> tuple[UploadResult | None, str]:
        """Analyse with the visitor's key if one came with the request. The key stays in this frame."""
        try:
            summarizer = summarizer_for(clean_key(self.headers.get(KEY_HEADER)))
        except BadKey as exc:
            return None, str(exc)
        except LLMUnavailable as exc:
            return analyse_uploads_full(files), ai_failure_note(exc)
        return analyse_uploads_full(files, summarizer=summarizer), ""

    def do_POST(self):
        path = self._path()
        if path == API_PATH:
            self._api()
            return
        if path not in ("/", "/index.html"):
            self._send(404, "Not found", "text/plain; charset=utf-8")
            return
        status, error, files = self._read_upload()
        if status != 200:
            self._form(status, f'<p class="err">{html.escape(error)}</p>')
            return
        result, error = self._analyse(files)
        if result is None:
            self._form(400, f'<p class="err">{html.escape(error)}</p>')
            return
        if not result.report:
            items = "".join(f"<li>{html.escape(w)}</li>" for w in result.warnings)
            self._form(422, f'<p class="err">No results could be read:</p><ul class="err">{items}</ul>')
            return
        self._send(200, result.report)

    def _api(self):
        status, error, files = self._read_upload()
        if status != 200:
            self._json(status, {"error": error})
            return
        result, error = self._analyse(files)
        if result is None:
            self._json(400, {"error": error})
            return
        if not result.report:
            self._json(422, {"error": "No results could be read.", "files": result.warnings})
            return
        headers = self._cors()
        headers["X-RunSense-Mode"] = result.mode
        if result.note or error:
            headers["X-RunSense-Note"] = (result.note or error).encode("ascii", "replace").decode()
        self._send(200, result.report, headers=headers)

    def log_message(self, fmt, *args):  # keep uploads, keys and client addresses out of logs
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):  # no tracebacks: they could hold request data
        import sys
        print(f"runsense: request failed: {sys.exc_info()[0].__name__}", file=sys.stderr)


def make_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return Server((host, port), Handler)


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    print(f"runsense upload UI on http://{host}:{port}")
    if os.environ.get("ANTHROPIC_API_KEY") and not server_key_allowed():
        print("note: ANTHROPIC_API_KEY is ignored by the upload UI; visitors bring their own key "
              "(set USE_SERVER_KEY=1 to use yours)")
    make_server(host, port).serve_forever()
