"""Small builders for synthetic runs used across tests."""

from runsense.model import Run, Status, TestResult

S = {"P": Status.PASSED, "F": Status.FAILED, "E": Status.ERROR, "S": Status.SKIPPED, "K": Status.FLAKY}


def make_run(idx: int, outcomes: dict[str, str], commit: str = "c1", config: str | None = "linux",
             messages: dict[str, str] | None = None, day: int | None = None) -> Run:
    """outcomes maps test_id -> letter (P/F/E/S/K)."""
    rid = f"run-{idx}"
    ts = f"2026-12-{(day or 10 + idx):02d}T10:00:00+00:00"
    run = Run(run_id=rid, timestamp=ts, commit=commit, config=config)
    for tid, letter in outcomes.items():
        status = S[letter]
        msg = None
        if status.is_failure:
            msg = (messages or {}).get(tid, f"AssertionError: assert {idx} == 0")
        run.results.append(TestResult(
            suite=tid.split("::")[0], test_id=tid, name=tid.split("::")[-1], status=status,
            message=msg, run_id=rid, timestamp=ts, retries=1 if letter == "K" else 0,
        ))
    return run


def series(test_id: str, letters: str, commits: str | None = None) -> list[Run]:
    """One run per letter; commits is an optional same-length string of commit labels."""
    return [make_run(i, {test_id: ch}, commit=(commits[i] if commits else f"c{i}"))
            for i, ch in enumerate(letters)]
