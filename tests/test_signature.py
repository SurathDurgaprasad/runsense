from runsense.signature import normalize_message, signature_for


def test_strips_numbers_and_line_numbers():
    a = normalize_message("Expected 200 but got 503 at line 42")
    b = normalize_message("Expected 200 but got 500 at line 97")
    assert a == b
    assert "<n>" in a


def test_strips_uuids_hex_and_timestamps():
    a = normalize_message(
        "Order 3f2b8c1e-9a4d-4e2b-b7c1-0d9e8f7a6b5c not found at 2026-12-20T10:15:02.123Z (ptr 0x7ffde3a1)"
    )
    b = normalize_message(
        "Order a1b2c3d4-0000-4111-8222-123456789abc not found at 2026-12-21T08:01:59Z (ptr 0x0042ab10)"
    )
    assert a == b
    assert "<uuid>" in a and "<ts>" in a and "<hex>" in a


def test_strips_windows_and_posix_paths():
    a = normalize_message(r"FileNotFoundError: C:\agents\work\12\s\config\app.yaml missing")
    b = normalize_message("FileNotFoundError: /home/runner/work/app/config/app.yaml missing")
    assert a == b
    assert "<path>" in a


def test_strips_ansi_and_collapses_whitespace():
    assert normalize_message("\x1b[31mError:\x1b[39m   boom\n\n  again") == "error: boom again"


def test_signature_uses_first_meaningful_line_and_exception_type():
    sig1 = signature_for("AssertionError: assert 3 == 4", "Traceback...\nfile.py:10: AssertionError")
    sig2 = signature_for("AssertionError: assert 7 == 9", "other trace")
    assert sig1 == sig2


def test_signature_falls_back_to_stack_trace_when_message_empty():
    sig = signature_for("", "java.net.SocketTimeoutException: Read timed out\n\tat x.y(Z.java:12)")
    assert "sockettimeoutexception" in sig


def test_signature_is_bounded_in_length():
    assert len(signature_for("x" * 5000, None)) <= 200
