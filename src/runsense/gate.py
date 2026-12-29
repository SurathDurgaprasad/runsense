"""CI gate: fail the build when there are more new failures than allowed."""

from __future__ import annotations

from dataclasses import dataclass, field

from .analysis import Analysis

EXIT_PASS = 0
EXIT_GATE_FAILED = 1
EXIT_USAGE = 2


@dataclass
class GateResult:
    passed: bool
    max_new_failures: int
    ignore_flaky: bool
    blocking: list[dict] = field(default_factory=list)
    ignored: list[dict] = field(default_factory=list)
    known: int = 0

    @property
    def exit_code(self) -> int:
        return EXIT_PASS if self.passed else EXIT_GATE_FAILED

    @property
    def reason(self) -> str:
        n = len(self.blocking)
        verdict = "PASSED" if self.passed else "FAILED"
        extra = f", {len(self.ignored)} ignored (flaky/quarantined)" if self.ignored else ""
        return (f"gate {verdict}: {n} new failure(s) (max allowed {self.max_new_failures})"
                f", {self.known} known{extra}")

    def to_dict(self) -> dict:
        return {
            "passed": self.passed,
            "exit_code": self.exit_code,
            "reason": self.reason,
            "max_new_failures": self.max_new_failures,
            "ignore_flaky": self.ignore_flaky,
            "new_failures": len(self.blocking),
            "known_failures": self.known,
            "blocking": self.blocking,
            "ignored": self.ignored,
        }


def evaluate_gate(analysis: Analysis, max_new_failures: int = 0, ignore_flaky: bool = False) -> GateResult:
    """Quarantined tests never block; flaky tests block unless ``ignore_flaky``."""
    blocking, ignored = [], []
    for f in analysis.new_failures:
        if f.get("quarantined") or (ignore_flaky and f.get("is_flaky")):
            ignored.append(f)
        else:
            blocking.append(f)
    return GateResult(
        passed=len(blocking) <= max_new_failures,
        max_new_failures=max_new_failures,
        ignore_flaky=ignore_flaky,
        blocking=blocking,
        ignored=ignored,
        known=len(analysis.known_failures),
    )
