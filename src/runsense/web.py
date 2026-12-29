"""Upload UI on the standard library (no framework). For local or single-tenant use.

``runsense serve`` shows a form. POST / with multipart files returns the HTML report for
them. Each uploaded file is one run, unless files carry the same run id in their metadata
(sharded results of one CI job), which are merged as the CLI does. Runs are ordered by the
time stored in them; a file without one counts as run in upload order. Uploads are parsed
in a temporary folder that is deleted before the response is sent; nothing is stored.

GET /healthz answers ``ok`` for a hosting platform's health check.
"""

from __future__ import annotations

import html
import os
import re
import tempfile
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from email.parser import BytesParser
from email.policy import default as default_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .analysis import analyze
from .loader import merge_runs
from .parsers import parse_file
from .report import render_html

MAX_UPLOAD = int(os.environ.get("RUNSENSE_MAX_UPLOAD_MB", "20")) * 1024 * 1024
MAX_FILES = 30
RATE_LIMIT = int(os.environ.get("RUNSENSE_RATE_LIMIT", "20"))  # analyses per client per hour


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

FORM = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>runsense</title><style>
:root{color-scheme:light dark;--bg:#E9EDEC;--panel:#FFFFFF;--well:#F3F6F5;--ink:#152027;--mute:#4C585F;--rule:#C6CFD2;
--red:#B3132B;--blue:#1C56B0;--housing:#162026;
--cond:"Barlow Semi Condensed","Bahnschrift SemiCondensed","Bahnschrift","DIN Alternate","Roboto Condensed","Arial Narrow",sans-serif;
--sans:"Barlow","Segoe UI",system-ui,-apple-system,sans-serif}
@media screen and (prefers-color-scheme:dark){:root{--bg:#1B2226;--panel:#232C31;--well:#1D2529;--ink:#E8EEEC;--mute:#A8B3B8;
--rule:#3A464D;--red:#FF7474;--blue:#82AEFF}}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.55 var(--sans)}
main{max-width:660px;margin:0 auto;padding:7vh 20px 48px}
.mark{display:flex;align-items:center;gap:9px;font:700 21px/1 var(--cond);margin-bottom:28px}
h1{font:700 clamp(34px,7vw,52px)/1.0 var(--cond);letter-spacing:-.01em;margin:0 0 12px;max-width:14ch}
p{margin:0 0 12px}
form{background:var(--panel);border:1px solid var(--rule);border-top:10px solid #C8172F;border-radius:14px;padding:22px;margin-top:22px}
label{display:block;font-weight:600;margin-bottom:8px}
input[type=file]{display:block;width:100%;min-height:128px;padding:22px 18px;margin:0 0 18px;border:2px dashed var(--rule);
border-radius:10px;background:var(--well);color:var(--ink);font:16px var(--sans);cursor:pointer}
input[type=file]:hover{border-color:var(--ink)}
input[type=file]::file-selector-button{font:600 16px var(--sans);min-height:44px;padding:0 16px;margin-right:14px;
border:2px solid var(--ink);border-radius:6px;background:var(--panel);color:var(--ink);cursor:pointer}
button{font:600 17px var(--sans);min-height:48px;background:var(--ink);color:var(--panel);border:2px solid var(--ink);
border-radius:6px;padding:0 22px;cursor:pointer}
button:hover{background:var(--blue);border-color:var(--blue);color:#fff}
:focus-visible{outline:3px solid var(--blue);outline-offset:3px}
p.small{color:var(--mute);font-size:15px;margin:14px 0 0}
.err{color:var(--ink);background:var(--panel);border:1px solid var(--rule);border-left:8px solid var(--red);
border-radius:4px 10px 10px 4px;padding:12px 16px;margin:14px 0 0}
ul.err{padding-left:36px}
ul.err li{overflow-wrap:anywhere}
</style></head><body><main>
<div class="mark"><svg width="18" height="28" viewBox="0 0 22 34" aria-hidden="true"><rect width="22" height="34" rx="6" fill="#162026"/><rect x="6" y="5" width="10" height="7" fill="#FF4B4B"/><circle cx="11" cy="17.5" r="4.2" fill="#5FA0FF"/><path d="M11 23 16 30H6z" fill="#FFC23D"/></svg>runsense</div>
<h1>Find out why the build is red</h1>
<p>Upload result files from one or more runs. runsense groups the failures by cause, flags flaky tests and suggests next steps.</p>
<div role="status">{msg}</div>
<form method="post" enctype="multipart/form-data">
<label for="f">Result files</label>
<input id="f" type="file" name="files" multiple accept=".xml,.json,.csv,.txt" required aria-describedby="f-help">
<button type="submit">Group the failures</button>
<p class="small" id="f-help">Choose files or drop them on the box. JUnit XML, Playwright JSON, pytest-json-report, Eggplant RunHistory.csv or LogFile.txt. Up to 30 files, {mb} MB in total. Each file is one run; files from the same CI run (same run id) are joined.</p>
<p class="small">Files are analysed and deleted straight away. Nothing is stored. Remove secrets or customer data from logs before you upload.</p>
</form></main></body></html>""".replace("{mb}", str(MAX_UPLOAD // (1024 * 1024)))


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


def analyse_uploads(files: list[tuple[str, bytes]], title: str = "Uploaded runs") -> tuple[str, list[str]]:
    """Return (HTML report, warnings). The report is empty when no file could be read."""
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
        return "", warnings or ["No test results found in the uploaded files."]
    report = render_html(analyze(runs), title=title)
    if warnings:
        items = "".join(f"<li>{html.escape(w)}</li>" for w in warnings)
        note = (f'<div class="skipped" role="status">Skipped {len(warnings)} file(s) that could not be read:'
                f'<ul>{items}</ul></div>')
        report = re.sub(r"(<body[^>]*>)", lambda m: m.group(1) + note, report, count=1)
    return report, warnings


class Handler(BaseHTTPRequestHandler):
    server_version = "runsense"

    def _send(self, code: int, body: str, ctype: str = "text/html; charset=utf-8"):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; img-src data:")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _client(self) -> str:
        return client_key(self.headers.get("X-Forwarded-For", ""), self.client_address[0])

    def _form(self, code: int, msg: str = ""):
        self._send(code, FORM.replace("{msg}", msg))

    def do_GET(self):
        if self.path.startswith("/healthz"):
            self._send(200, "ok", "text/plain; charset=utf-8")
            return
        self._form(200)

    def do_POST(self):
        if not LIMITER.allow(self._client()):
            self._form(429, '<p class="err">You have reached the hourly limit. Try again in an hour, '
                            'or run the free CLI locally.</p>')
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        ctype = self.headers.get("Content-Type", "")
        if length <= 0 or length > MAX_UPLOAD or "multipart/form-data" not in ctype:
            self._form(413 if length > MAX_UPLOAD else 400,
                       f'<p class="err">Choose result files under {MAX_UPLOAD // (1024 * 1024)} MB in total '
                       f'and try again.</p>')
            return
        report, warnings = analyse_uploads(parse_multipart(self.rfile.read(length), ctype))
        if not report:
            items = "".join(f"<li>{html.escape(w)}</li>" for w in warnings)
            self._form(422, f'<p class="err">No results could be read:</p><ul class="err">{items}</ul>')
            return
        self._send(200, report)

    def log_message(self, fmt, *args):  # keep uploads and client addresses out of logs
        pass


def make_server(host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), Handler)


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    print(f"runsense upload UI on http://{host}:{port}")
    make_server(host, port).serve_forever()
