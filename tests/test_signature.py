from runsense.signature import normalise, signature


def test_numbers_ids_and_quoted_values_are_masked():
    a = normalise("Timed out after 30000ms waiting for selector '#coupon-apply'")
    b = normalise("Timed out after 15000ms waiting for selector '#coupon-apply'")
    assert a == b
    assert "30000" not in a


def test_ip_uuid_hex_and_paths_masked():
    m = normalise("Connection refused to 10.0.3.17:8443 req 3f2b1c9e-1a2b-4c3d-8e9f-001122334455 at 0x7ffde12 in /home/ci/build/app.py")
    assert "10.0.3.17" not in m and "3f2b1c9e" not in m and "0x7ffde12" not in m and "/home/ci" not in m


def test_different_errors_get_different_signatures():
    assert signature("AssertionError: assert 1 == 2") != signature("TimeoutError: waited 30s")


def test_same_error_shape_same_signature_across_values():
    assert signature("AssertionError: assert 1499.0 == 1529.0") == signature("AssertionError: assert 799.0 == 829.0")
