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
