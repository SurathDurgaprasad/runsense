"""Tiny upload UI on the standard library (no framework). For local or single-tenant use.

POST / with multipart files: each file is one run, in upload order. Returns the HTML report.
"""
from __future__ import annotations

import html
import os
import re
import tempfile
import threading
import time
from collections import defaultdict, deque
from email.parser import BytesParser
from email.policy import default as default_policy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .analysis import analyse
from .parsers import parse_file
from .report import render_html

MAX_UPLOAD = int(os.environ.get("RUNSENSE_MAX_UPLOAD_MB", "20")) * 1024 * 1024
MAX_FILES = 30
RATE_LIMIT = int(os.environ.get("RUNSENSE_RATE_LIMIT", "20"))  # analyses per IP per hour


class RateLimiter:
    """Sliding-window limit per client key. In-memory: fine for one instance."""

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

FORM = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>RunSense</title><style>
body{margin:0;background:#EEF1F4;color:#1B2A3A;font:16px/1.5 system-ui,sans-serif}
main{max-width:620px;margin:10vh auto;padding:0 20px}
h1{font:600 34px "Bahnschrift","DIN Alternate","Arial Narrow",sans-serif;margin:0 0 8px}
form{background:#fff;border:1px solid #D3DAE2;border-radius:8px;padding:22px;margin-top:20px}
input[type=file]{display:block;margin:10px 0 18px}
button{font:600 16px system-ui;background:#1B2A3A;color:#fff;border:0;border-radius:6px;padding:10px 18px;cursor:pointer}
button:focus-visible{outline:3px solid #2B6CB0;outline-offset:2px}
p.small{color:#5E7186;font-size:14px}.err{color:#8E1F26}
</style></head><body><main>
<h1>Find out why the build is red</h1>
<p>Upload result files from one or more runs, oldest first. RunSense groups the failures, flags flaky tests and suggests fixes.</p>
{msg}
<form method="post" enctype="multipart/form-data">
<label for="f"><b>Result files</b></label>
<input id="f" type="file" name="files" multiple accept=".xml,.json,.txt" required>
<button type="submit">Analyse runs</button>
<p class="small">JUnit XML, Playwright JSON, pytest-json-report or Eggplant LogFile.txt. Up to 30 files, {mb} MB in total.</p>
<p class="small">Files are analysed in memory and deleted straight away. Nothing is stored. Remove secrets or customer data from logs before you upload.</p>
</form></main></body></html>""".replace("{mb}", str(MAX_UPLOAD // (1024 * 1024)))


def parse_multipart(body: bytes, content_type: str) -> list[tuple[str, bytes]]:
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
    warnings, results, order = [], [], []
    with tempfile.TemporaryDirectory() as tmp:
        for i, (name, data) in enumerate(files[:MAX_FILES], 1):
            path = Path(tmp) / f"{i:02d}-{name}"
            path.write_bytes(data)
            run_id = f"run {i}: {Path(name).stem}"
            try:
                rs = parse_file(path, run_id=run_id)
            except Exception as e:  # malformed XML/JSON from users must never crash the server
                warnings.append(f"{name}: {e}")
                continue
            if rs:
                results.extend(rs)
                order.append(run_id)
    if not results:
        return "", warnings or ["No test results found in the uploaded files."]
    report = render_html(analyse(results, run_order=order), title=title)
    if warnings:
        items = "".join(f"<li>{html.escape(w)}</li>" for w in warnings)
        note = (f'<div style="max-width:1040px;margin:16px auto 0;padding:10px 20px;background:#FFF4D6;'
                f'font:14px system-ui,sans-serif">Skipped {len(warnings)} file(s):<ul style="margin:4px 0">{items}</ul></div>')
        report = report.replace("<body>", "<body>" + note, 1)
    return report, warnings


class Handler(BaseHTTPRequestHandler):
    server_version = "RunSense/0.1"

    def _send(self, code: int, body: str):
        data = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; img-src data:")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _client(self) -> str:
        # Behind a proxy (Render, Fly, Cloud Run) the first X-Forwarded-For hop is the client.
        fwd = self.headers.get("X-Forwarded-For", "")
        return fwd.split(",")[0].strip() if fwd else self.client_address[0]

    def do_GET(self):
        if self.path.startswith("/healthz"):
            data = b"ok"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(data)
            return
        self._send(200, FORM.replace("{msg}", ""))

    def do_POST(self):
        if not LIMITER.allow(self._client()):
            self._send(429, FORM.replace("{msg}", '<p class="err">You have reached the hourly limit. Try again in an hour, or run the free CLI locally.</p>'))
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        ctype = self.headers.get("Content-Type", "")
        if length <= 0 or length > MAX_UPLOAD or "multipart/form-data" not in ctype:
            self._send(413 if length > MAX_UPLOAD else 400,
                       FORM.replace("{msg}", f'<p class="err">Choose result files under {MAX_UPLOAD // (1024 * 1024)} MB in total and try again.</p>'))
            return
        report, warnings = analyse_uploads(parse_multipart(self.rfile.read(length), ctype))
        if not report:
            items = "".join(f"<li>{html.escape(w)}</li>" for w in warnings)
            self._send(422, FORM.replace("{msg}", f'<p class="err">No results could be read:</p><ul class="err">{items}</ul>'))
            return
        self._send(200, report)

    def log_message(self, fmt, *args):  # keep uploads out of logs
        pass


def serve(host: str = "127.0.0.1", port: int = 8765):
    print(f"RunSense upload UI on http://{host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
