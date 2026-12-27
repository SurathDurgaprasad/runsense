"""Normalised data model shared by every parser and analysis step."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class Status(str, Enum):
    PASSED = "passed"
    FAILED = "failed"
    ERROR = "error"
    SKIPPED = "skipped"
    FLAKY = "flaky"  # passed only after one or more retries

    @property
    def is_failure(self) -> bool:
        return self in (Status.FAILED, Status.ERROR)

    @property
    def is_pass(self) -> bool:
        return self in (Status.PASSED, Status.FLAKY)


@dataclass
class TestResult:
    """One test outcome in one run, independent of the source format."""

    __test__ = False  # keep pytest from collecting this class

    suite: str
    test_id: str
    name: str
    status: Status
    file: str | None = None
    duration: float = 0.0
    message: str | None = None
    stack_trace: str | None = None
    retries: int = 0
    run_id: str | None = None
    timestamp: str | None = None
    attachments: list[str] = field(default_factory=list)
    source_format: str | None = None
    phase: str | None = None  # "setup" / "call" / "teardown" when known

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "TestResult":
        data = dict(d)
        data["status"] = Status(data["status"])
        data["attachments"] = list(data.get("attachments") or [])
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass
class Run:
    """A CI run: one or more result files that share a run id."""

    run_id: str
    timestamp: str | None = None
    commit: str | None = None
    branch: str | None = None
    config: str | None = None
    source: str | None = None
    results: list[TestResult] = field(default_factory=list)

    def counts(self) -> dict[str, int]:
        c = {s.value: 0 for s in (Status.PASSED, Status.FAILED, Status.ERROR, Status.SKIPPED, Status.FLAKY)}
        for r in self.results:
            c[r.status.value] += 1
        c["total"] = len(self.results)
        return c

    def to_dict(self, include_results: bool = True) -> dict[str, Any]:
        d: dict[str, Any] = {
            "run_id": self.run_id, "timestamp": self.timestamp, "commit": self.commit,
            "branch": self.branch, "config": self.config, "source": self.source,
            "counts": self.counts(),
        }
        if include_results:
            d["results"] = [r.to_dict() for r in self.results]
        return d
