from pathlib import Path
from runsense.web import parse_multipart, analyse_uploads

FX = Path(__file__).parent / "fixtures"


def _body(files, boundary="XyZ"):
    parts = []
    for field, name, data in files:
        parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"{field}\"; filename=\"{name}\"\r\n"
                     f"Content-Type: application/octet-stream\r\n\r\n".encode() + data + b"\r\n")
    return b"".join(parts) + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def test_multipart_returns_files_with_safe_names():
    body, ctype = _body([("files", "../../etc/run1.xml", b"<a/>"), ("files", "b.json", b"{}")])
    files = parse_multipart(body, ctype)
    assert [f[0] for f in files] == ["run1.xml", "b.json"]
    assert files[0][1] == b"<a/>"


def test_analyse_uploads_treats_each_file_as_a_run_and_skips_bad_ones():
    files = [("night1.xml", (FX / "junit_basic.xml").read_bytes()),
             ("junk.txt", b"not a result"),
             ("night2.json", (FX / "playwright_basic.json").read_bytes())]
    html, warnings = analyse_uploads(files)
    assert "<!DOCTYPE html>" in html
    assert any("junk.txt" in w for w in warnings)


def test_rate_limiter_blocks_after_limit_and_resets_after_window():
    from runsense.web import RateLimiter
    rl = RateLimiter(limit=2, window_s=60)
    assert rl.allow("1.2.3.4", now=0) and rl.allow("1.2.3.4", now=1)
    assert not rl.allow("1.2.3.4", now=2)
    assert rl.allow("5.6.7.8", now=2)
    assert rl.allow("1.2.3.4", now=61)


def test_skipped_files_are_listed_on_the_report():
    files = [("night1.xml", (FX / "junit_basic.xml").read_bytes()), ("junk.txt", b"nope")]
    html, warnings = analyse_uploads(files)
    assert "junk.txt" in html


def test_form_tells_people_files_are_not_kept():
    from runsense.web import FORM
    assert "Nothing is stored" in FORM


def test_cli_serve_reads_port_from_env(monkeypatch):
    import runsense.web as web
    seen = {}
    monkeypatch.setattr(web, "serve", lambda host, port: seen.update(host=host, port=port))
    monkeypatch.setenv("PORT", "10000")
    from runsense.cli import main
    main(["serve", "--host", "0.0.0.0"])
    assert seen == {"host": "0.0.0.0", "port": 10000}
