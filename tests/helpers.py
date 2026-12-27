from runsense.model import Status, TestResult


def r(test_id, status, run, msg=""):
    st = {"P": Status.PASSED, "F": Status.FAILED, "E": Status.ERROR, "S": Status.SKIPPED}[status]
    return TestResult(test_id=test_id, name=test_id.split("::")[-1], status=st, run_id=run, message=msg)


def history(test_id, pattern, msg="AssertionError: boom"):
    """history('t', 'PPFPF') -> results for runs r1..r5"""
    return [r(test_id, s, f"r{i + 1}", msg if s in "FE" else "") for i, s in enumerate(pattern)]
