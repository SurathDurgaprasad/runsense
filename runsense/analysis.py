"""Group failures by signature, detect flaky tests, regressions and persistent failures."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from .causes import Diagnosis, classify, subject_of
from .model import Status, TestResult
from .signature import error_type, normalise, signature


@dataclass
class Cluster:
    signature: str
    pattern: str
    error_type: str
    diagnosis: Diagnosis
    tests: set[str] = field(default_factory=set)
    occurrences: int = 0
    runs: set[str] = field(default_factory=set)
    sample_message: str = ""
    sample_trace: str = ""
    sample_test: str = ""
    is_new: bool = False
    flaky_tests: set[str] = field(default_factory=set)
    ai: dict | None = None  # filled by llm.enrich() when an API key is configured
    is_incident: bool = False  # caused a run-wide outage in at least one run
    has_regression: bool = False  # includes a test that passed before and fails in the latest run

    subject: str = ""

    @property
    def headline(self) -> str:
        if self.ai and self.ai.get("summary"):
            return self.ai["summary"]
        return f"{self.diagnosis.label}: {self.subject}" if self.subject else self.diagnosis.label


@dataclass
class FlakyTest:
    test_id: str
    passes: int
    fails: int
    flips: int
    retry_passes: int
    history: str
    score: float  # 0..1, higher = flakier


@dataclass
class Incident:
    """Many tests failing the same environmental way in one run: an outage, not a test problem."""
    run_id: str
    signature: str
    label: str
    tests: int
    pattern: str


@dataclass
class TestTrend:
    __test__ = False
    test_id: str
    history: str
    last_message: str


@dataclass
class Analysis:
    runs: list[str]
    run_totals: dict[str, Counter]
    clusters: list[Cluster]
    flaky: list[FlakyTest]
    new_failures: list[TestTrend]
    persistent: list[TestTrend]
    total_tests: int
    incidents: list[Incident] = field(default_factory=list)

    @property
    def latest_run(self) -> str:
        return self.runs[-1] if self.runs else ""

    @property
    def latest_pass_rate(self) -> float:
        c = self.run_totals.get(self.latest_run, Counter())
        executed = c[Status.PASSED] + c[Status.FAILED] + c[Status.ERROR]
        return round(100.0 * c[Status.PASSED] / executed, 1) if executed else 0.0

    def latest_failures(self) -> int:
        c = self.run_totals.get(self.latest_run, Counter())
        return c[Status.FAILED] + c[Status.ERROR]


_SYMBOL = {Status.PASSED: "P", Status.FAILED: "F", Status.ERROR: "F", Status.SKIPPED: "-"}
INCIDENT_CATEGORIES = {"network", "server-error", "environment", "auth"}
INCIDENT_MIN_TESTS = 3
INCIDENT_MIN_SHARE = 0.2


def analyse(results: list[TestResult], run_order: list[str] | None = None) -> Analysis:
    runs = list(run_order) if run_order else list(dict.fromkeys(r.run_id for r in results))
    latest = runs[-1] if runs else ""

    totals: dict[str, Counter] = {run: Counter() for run in runs}
    by_test: dict[str, dict[str, TestResult]] = defaultdict(dict)
    for res in results:
        totals.setdefault(res.run_id, Counter())[res.status] += 1
        by_test[res.test_id][res.run_id] = res

    # ---------------------------------------------------------------- clusters
    clusters: dict[str, Cluster] = {}
    sig_of: dict[int, str] = {}
    per_run_sig: dict[tuple[str, str], set[str]] = defaultdict(set)
    for res in results:
        if not res.status.is_bad:
            continue
        sig = sig_of[id(res)] = signature(res.message or res.error_type or "no message")
        per_run_sig[(res.run_id, sig)].add(res.test_id)
        c = clusters.get(sig)
        if c is None:
            c = clusters[sig] = Cluster(
                signature=sig, pattern=normalise(res.message) or "(no message)",
                error_type=res.error_type or error_type(res.message),
                diagnosis=classify(res.message, res.trace), subject=subject_of(res.message),
                sample_message=res.message, sample_trace=res.trace, sample_test=res.test_id)
        c.tests.add(res.test_id)
        c.occurrences += 1
        c.runs.add(res.run_id)
        if res.run_id == latest:  # prefer the latest example
            c.sample_message, c.sample_trace, c.sample_test = res.message, res.trace, res.test_id
    for c in clusters.values():
        c.is_new = len(runs) > 1 and c.runs == {latest}

    # ---------------------------------------------------------------- run-wide incidents
    incidents: list[Incident] = []
    incident_keys: set[tuple[str, str]] = set()
    for (run, sig), tests in per_run_sig.items():
        c = clusters[sig]
        executed = sum(v for k, v in totals.get(run, Counter()).items() if k is not Status.SKIPPED)
        if (c.diagnosis.category in INCIDENT_CATEGORIES and len(tests) >= INCIDENT_MIN_TESTS
                and len(tests) >= INCIDENT_MIN_SHARE * executed):
            incident_keys.add((run, sig))
            c.is_incident = True
            incidents.append(Incident(run, sig, c.diagnosis.label, len(tests), c.pattern))
    incidents.sort(key=lambda i: (runs.index(i.run_id) if i.run_id in runs else 0, -i.tests))

    def symbol(res: TestResult) -> str:
        if res.status.is_bad and (res.run_id, sig_of[id(res)]) in incident_keys:
            return "!"
        if res.status is Status.PASSED and res.retries_failed:
            return "R"
        return _SYMBOL[res.status]

    # ---------------------------------------------------------------- per-test history
    flaky, new_failures, persistent = [], [], []
    for tid, per_run in by_test.items():
        hist = "".join(symbol(per_run[run]) if run in per_run else "." for run in runs)
        executed = ["P" if ch == "R" else ch for ch in hist if ch in "PFR"]
        passes, fails = executed.count("P"), executed.count("F")
        flips = sum(1 for a, b in zip(executed, executed[1:]) if a != b)
        retry_passes = sum(1 for res in per_run.values() if res.status is Status.PASSED and res.retries_failed)
        last = per_run.get(latest)
        last_msg = last.message if last else ""

        is_flaky = retry_passes > 0 or (passes and fails and flips >= 2)
        if is_flaky:
            score = min(1.0, (flips / max(1, len(executed) - 1)) * 0.7 + (0.3 if retry_passes else 0) + 0.1 * retry_passes)
            flaky.append(FlakyTest(tid, passes, fails, flips, retry_passes, hist, round(score, 2)))
        elif executed and executed[-1] == "F" and fails == len(executed) and len(executed) > 1:
            persistent.append(TestTrend(tid, hist, last_msg))
        elif executed and executed[-1] == "F" and passes and flips == 1:
            new_failures.append(TestTrend(tid, hist, last_msg))

    new_ids = {t.test_id for t in new_failures}
    for c in clusters.values():
        c.flaky_tests = {f.test_id for f in flaky} & c.tests
        c.has_regression = latest in c.runs and bool(new_ids & c.tests)

    # Rank by what needs attention now: hits the latest run, is new, isn't a past outage, then size.
    ordered = sorted(clusters.values(), key=lambda c: (latest not in c.runs, not c.is_new, not c.has_regression,
                                                       c.tests <= c.flaky_tests, c.is_incident,
                                                       -len(c.tests), -c.occurrences, c.pattern))
    flaky.sort(key=lambda f: (-f.score, f.test_id))
    return Analysis(runs=runs, run_totals=totals, clusters=ordered, flaky=flaky,
                    new_failures=sorted(new_failures, key=lambda t: t.test_id),
                    persistent=sorted(persistent, key=lambda t: t.test_id), total_tests=len(by_test),
                    incidents=incidents)
