"""Core data model shared by parsers, analysis and reporting."""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum


class Status(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"

    @property
    def is_bad(self) -> bool:
        return self in (Status.FAILED, Status.ERROR)


@dataclass
class TestResult:
    """One test's outcome in one run (after retries are folded in)."""

    __test__ = False  # stop pytest collecting this class

    test_id: str
    name: str
    status: Status
    run_id: str
    suite: str = ""
    file: str = ""
    message: str = ""
    trace: str = ""
    duration_s: float = 0.0
    retries_failed: int = 0          # failed attempts before the final one
    source_format: str = ""
    error_type: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["status"] = self.status.value
        return d
