"""Upload UI: multipart parsing, analysis of uploads, rate limit, and a real localhost round trip."""

import threading
import urllib.error
import urllib.request

import pytest

import runsense.web as web
from conftest import PARSERS, RUNS
from runsense.web import FORM, RateLimiter, analyse_uploads, parse_multipart


def _body(files, boundary="XyZ"):
    parts = []
    for field, name, data in files:
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{name}\"\r\n"
                     f"Content-Type: application/octet-stream\r\n\r\n".encode() + data + b"\r\n")
    return b"".join(parts) + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def test_multipart_returns_files_with_safe_names():
    body, ctype = _body([("files", "../../etc/run1.xml", b"<a/>"), ("files", "my run;1.json", b"{}")])
    files = parse_multipart(body, ctype)
    assert [f[0] for f in files] == ["run1.xml", "my_run_1.json"]
    assert files[0][1] == b"<a/>"


def test_each_file_is_a_run_and_bad_files_are_listed():
    files = [("surefire.xml", (PARSERS / "junit_surefire.xml").read_bytes()),
             ("junk.xml", b"<not closed"),
             ("pw.json", (PARSERS / "playwright_report.json").read_bytes())]
    report, warnings = analyse_uploads(files)
    assert report.startswith("<!DOCTYPE html>")
    assert len(warnings) == 1 and warnings[0].startswith("junk.xml")
    assert "junk.xml" in report  # skipped files are shown on the report
    assert "<script" not in report.lower()


@pytest.fixture
def seen_runs(monkeypatch):
    """Record the run ids the upload UI hands to analyze()."""
    seen = []
    real = web.analyze
    monkeypatch.setattr(web, "analyze", lambda runs, **kw: (seen.extend(r.run_id for r in runs), real(runs, **kw))[1])
    return seen


def test_files_of_one_ci_run_are_joined_like_the_cli(seen_runs):
    # every file of ci-1045 carries run_id ci-1045 in its metadata, as the CLI loader sees too
    files = [(p.name, p.read_bytes()) for p in sorted((RUNS / "ci-1045").rglob("*")) if p.is_file()]
    report, warnings = analyse_uploads(files)
    assert warnings == [] and report
    assert seen_runs == ["ci-1045"]


def test_files_without_run_id_keep_upload_order(seen_runs):
    data = (PARSERS / "junit_nested.xml").read_bytes()
    assert b"run_id" not in data  # the fixture carries no run id of its own
    analyse_uploads([("night1.xml", data), ("night2.xml", data)])
    assert seen_runs == ["upload 1: night1", "upload 2: night2"]


def test_nothing_readable_gives_no_report():
    report, warnings = analyse_uploads([("junk.txt", b"nope")])
    assert report == "" and warnings


def test_rate_limiter_blocks_after_limit_and_resets_after_window():
    rl = RateLimiter(limit=2, window_s=60)
    assert rl.allow("1.2.3.4", now=0) and rl.allow("1.2.3.4", now=1)
    assert not rl.allow("1.2.3.4", now=2)
    assert rl.allow("5.6.7.8", now=2)
    assert rl.allow("1.2.3.4", now=61)


def test_client_key_uses_the_hop_the_proxy_added():
    from runsense.web import client_key
    assert client_key("", "10.0.0.5") == "10.0.0.5"
    assert client_key("203.0.113.7", "10.0.0.5") == "203.0.113.7"
    # a client that sends its own header cannot pick its key
    assert client_key("1.1.1.1, 203.0.113.7", "10.0.0.5") == "203.0.113.7"


def test_form_tells_people_files_are_not_kept():
    assert "Nothing is stored" in FORM and "{msg}" in FORM and "{mb}" not in FORM


def test_cli_serve_reads_port_from_env(monkeypatch):
    seen = {}
    monkeypatch.setattr(web, "serve", lambda host, port: seen.update(host=host, port=port))
    monkeypatch.setenv("PORT", "10000")
    from runsense.cli import main
    assert main(["serve", "--host", "0.0.0.0"]) == 0
    assert seen == {"host": "0.0.0.0", "port": 10000}


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(web, "LIMITER", RateLimiter(limit=2))
    httpd = web.make_server("127.0.0.1", 0)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _open(url, data=None, ctype=None):
    req = urllib.request.Request(url, data=data, headers={"Content-Type": ctype} if ctype else {})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # localhost only
    try:
        with opener.open(req, timeout=10) as resp:
            return resp.status, dict(resp.headers), resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


def test_http_round_trip(server):
    status, _, body = _open(server + "/healthz")
    assert (status, body) == (200, "ok")
    status, headers, body = _open(server + "/")
    assert status == 200 and "Find out why the build is red" in body
    assert "default-src 'none'" in headers["Content-Security-Policy"]

    payload, ctype = _body([("files", "surefire.xml", (PARSERS / "junit_surefire.xml").read_bytes())])
    status, _, body = _open(server + "/", payload, ctype)
    assert status == 200 and body.startswith("<!DOCTYPE html>")

    payload, ctype = _body([("files", "junk.txt", b"nope")])
    status, _, body = _open(server + "/", payload, ctype)
    assert status == 422 and "No results could be read" in body

    status, _, body = _open(server + "/", payload, ctype)   # third POST from this client
    assert status == 429


def test_http_rejects_non_multipart(server):
    status, _, body = _open(server + "/", b"x=1", "application/x-www-form-urlencoded")
    assert status == 400 and "try again" in body


# --- bring your own key -------------------------------------------------------------------

VISITOR_KEY = "fake-visitor-key-for-tests-0123456789"
SERVER_KEY = "fake-server-key-for-tests-9876543210"


class FakeSummarizer:
    """Stands in for AnthropicSummarizer: records the key it was built with, makes no call."""
    made = []
    fail_with = None

    def __init__(self, api_key=None, use_env_key=True, **_):
        import os
        self.api_key = api_key or (os.environ.get("ANTHROPIC_API_KEY") if use_env_key else None)
        FakeSummarizer.made.append(self.api_key)

    def summarize(self, analysis):
        if FakeSummarizer.fail_with:
            raise FakeSummarizer.fail_with
        return "Fake Claude summary: start with the network cluster."


@pytest.fixture
def fake_claude(monkeypatch):
    FakeSummarizer.made = []
    FakeSummarizer.fail_with = None
    monkeypatch.setattr(web, "AnthropicSummarizer", FakeSummarizer)
    monkeypatch.delenv("USE_SERVER_KEY", raising=False)
    monkeypatch.setenv("ANTHROPIC_API_KEY", SERVER_KEY)  # present, and must be ignored by default
    return FakeSummarizer


def _post_api(server, headers=None, files=None):
    files = files or [("files", "surefire.xml", (PARSERS / "junit_surefire.xml").read_bytes())]
    payload, ctype = _body(files)
    req = urllib.request.Request(server + web.API_PATH, data=payload,
                                 headers={"Content-Type": ctype, **(headers or {})})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=10) as resp:
            return resp.status, dict(resp.headers), resp.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode()


def _no_key_anywhere(capfd, *texts):
    out, err = capfd.readouterr()
    for text in (out, err, *texts):
        assert VISITOR_KEY not in text and SERVER_KEY not in text


def test_header_key_is_used_for_that_request(server, fake_claude, capfd):
    status, headers, body = _post_api(server, {"X-Anthropic-Key": VISITOR_KEY})
    assert status == 200 and headers["X-RunSense-Mode"] == "ai"
    assert "Fake Claude summary" in body
    assert fake_claude.made == [VISITOR_KEY]
    _no_key_anywhere(capfd, body, str(headers))


def test_no_header_gives_template_mode_and_ignores_the_server_key(server, fake_claude, capfd):
    status, headers, body = _post_api(server)
    assert status == 200 and headers["X-RunSense-Mode"] == "template"
    assert "Fake Claude summary" not in body
    assert fake_claude.made == []  # ANTHROPIC_API_KEY is set, but USE_SERVER_KEY is not
    _no_key_anywhere(capfd, body, str(headers))


def test_server_key_only_with_explicit_opt_in(server, fake_claude, monkeypatch):
    monkeypatch.setenv("USE_SERVER_KEY", "1")
    status, headers, _ = _post_api(server)
    assert status == 200 and headers["X-RunSense-Mode"] == "ai"
    assert fake_claude.made == [SERVER_KEY]


def test_failed_ai_call_keeps_the_report_and_never_echoes_the_key(server, fake_claude, capfd):
    class AuthenticationError(Exception):
        pass
    fake_claude.fail_with = AuthenticationError(f"401 invalid x-api-key {VISITOR_KEY}")
    status, headers, body = _post_api(server, {"X-Anthropic-Key": VISITOR_KEY})
    assert status == 200 and headers["X-RunSense-Mode"] == "template"
    assert "did not accept this API key" in headers["X-RunSense-Note"]
    assert body.startswith("<!DOCTYPE html>")
    _no_key_anywhere(capfd, body, str(headers))


def test_malformed_key_is_refused_without_echoing_it(server, fake_claude, capfd):
    bad = "fake key with spaces in it 0123456789"
    status, _, body = _post_api(server, {"X-Anthropic-Key": bad})
    assert status == 400 and "not complete" in body and bad not in body
    assert fake_claude.made == []
    _no_key_anywhere(capfd, body)


def test_plain_form_post_also_honours_the_header(server, fake_claude):
    payload, ctype = _body([("files", "surefire.xml", (PARSERS / "junit_surefire.xml").read_bytes())])
    req = urllib.request.Request(server + "/", data=payload,
                                 headers={"Content-Type": ctype, "X-Anthropic-Key": VISITOR_KEY})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=10) as resp:
        body = resp.read().decode()
    assert "Fake Claude summary" in body and VISITOR_KEY not in body


def _options(server, origin):
    req = urllib.request.Request(server + web.API_PATH, method="OPTIONS",
                                 headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                          "Access-Control-Request-Headers": "x-anthropic-key"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=10) as resp:
        return resp.status, dict(resp.headers)


def test_cors_allows_pages_and_localhost_with_the_key_header(server):
    for origin in ("https://surathdurgaprasad.github.io", "http://localhost:8000", "http://127.0.0.1:5500"):
        status, headers = _options(server, origin)
        assert status == 204 and headers["Access-Control-Allow-Origin"] == origin
        assert "X-Anthropic-Key" in headers["Access-Control-Allow-Headers"]
    status, headers = _options(server, "https://evil.example")
    assert "Access-Control-Allow-Origin" not in headers


def test_api_response_exposes_mode_to_the_pages_origin(server, fake_claude):
    status, headers, _ = _post_api(server, {"Origin": "https://surathdurgaprasad.github.io"})
    assert headers["Access-Control-Allow-Origin"] == "https://surathdurgaprasad.github.io"
    assert "X-RunSense-Mode" in headers["Access-Control-Expose-Headers"]


def test_extra_cors_origins_from_env(monkeypatch):
    monkeypatch.setenv("RUNSENSE_CORS_ORIGINS", "https://fork.example, https://other.example/")
    assert web.allowed_origin("https://fork.example") and web.allowed_origin("https://other.example")
    assert not web.allowed_origin("https://surathdurgaprasad.github.io.evil.example")
    assert not web.allowed_origin("http://localhost.evil.example")


def test_page_scripts_are_served_and_others_are_not(server):
    status, headers, body = _open(server + "/static/byok.js")
    assert status == 200 and "RunSenseKey" in body and headers["Content-Type"].startswith("text/javascript")
    status, _, _ = _open(server + "/static/../web.py")
    assert status == 404
    status, _, _ = _open(server + "/static/upload.html")
    assert status == 404
    status, headers, body = _open(server + "/")
    assert "script-src 'self'" in headers["Content-Security-Policy"]
    assert 'id="apikey"' in body and 'type="password"' in body and 'value=' not in body.split('id="apikey"')[1].split(">")[0]


def test_key_panel_text():
    for text in ("Your Claude API key", "Remember on this device", "Remove key",
                 "Your key stays in this browser. It is sent only with your own AI requests and is never stored on our server.",
                 "https://platform.claude.com/settings/keys",
                 "Template mode: add your Claude key for AI-written results"):
        assert text in FORM, text
