"""Triage pipeline: current snapshot, clusters, new vs known, flaky, trends."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone

from .baseline import Baseline
from .categorize import Category, categorize, next_steps, suspected_owner
from .flaky import DEFAULT_FLIP_THRESHOLD, DEFAULT_QUARANTINE_SCORE, FlakyInfo, compute_flakiness, quarantine_list
from .model import Run, Status, TestResult
from .signature import signature_for

# Failures that block many tests at once get a small boost in the ranking.
_CATEGORY_WEIGHT = {
    Category.INFRA: 3, Category.ENVIRONMENT: 3, Category.SETUP_TEARDOWN: 3, Category.NETWORK: 2,
    Category.TIMEOUT: 1, Category.LOCATOR: 1, Category.ASSERTION: 1, Category.UNKNOWN: 0,
}


@dataclass
class Cluster:
    id: str
    signature: str
    category: str
    suspected_owner: str
    next_steps: list[str]
    test_ids: list[str]
    tests: list[dict]
    occurrences: int
    runs_affected: int
    impact: int
    is_new: bool
    sample_message: str | None
    sample_stack: str | None
    suites: list[str]
    formats: list[str]
    flaky_members: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Analysis:
    generated_at: str
    summary: dict
    runs: list[dict]
    clusters: list[Cluster]
    new_failures: list[dict]
    known_failures: list[dict]
    flaky: list[FlakyInfo]
    quarantine: list[FlakyInfo]
    trends: list[dict]
    current: list[TestResult]
    llm_summary: str | None = None

    def to_dict(self) -> dict:
        return {
            "generated_at": self.generated_at,
            "summary": self.summary,
            "runs": self.runs,
            "clusters": [c.to_dict() for c in self.clusters],
            "new_failures": self.new_failures,
            "known_failures": self.known_failures,
            "flaky": [f.to_dict() for f in self.flaky],
            "quarantine": [q.test_id for q in self.quarantine],
            "trends": self.trends,
            "llm_summary": self.llm_summary,
        }


def _ts(value: str | None) -> datetime:
    return datetime.fromisoformat(value) if value else datetime.min.replace(tzinfo=timezone.utc)


def _pass_rate(counts: dict) -> float:
    executed = counts["total"] - counts["skipped"]
    return round((counts["passed"] + counts["flaky"]) / executed, 4) if executed else 1.0


def _counts(results: list[TestResult]) -> dict:
    c = {s.value: 0 for s in Status}
    for r in results:
        c[r.status.value] += 1
    c["total"] = len(results)
    return c


def analyze(
    runs: list[Run],
    history: list[Run] | None = None,
    baseline: Baseline | None = None,
    flip_threshold: float = DEFAULT_FLIP_THRESHOLD,
    quarantine_score: float = DEFAULT_QUARANTINE_SCORE,
) -> Analysis:
    input_ids = {r.run_id for r in runs}
    history = [h for h in (history or []) if h.run_id not in input_ids]
    all_runs = sorted(history + list(runs), key=lambda r: _ts(r.timestamp))
    run_ts = {r.run_id: _ts(r.timestamp) for r in all_runs}

    # current snapshot: latest result per test across the input runs
    current: dict[str, TestResult] = {}
    for run in sorted(runs, key=lambda r: _ts(r.timestamp)):
        for r in run.results:
            current[r.test_id] = r

    # failures seen anywhere, for "known" checks and runs_affected
    # keyed by (test id, signature): a test failing in a new way is a new failure mode
    failed_before: dict[tuple[str, str], list[datetime]] = {}
    sig_runs: dict[str, set[str]] = {}
    for run in all_runs:
        for r in run.results:
            if r.status.is_failure:
                sig = signature_for(r.message, r.stack_trace)
                failed_before.setdefault((r.test_id, sig), []).append(run_ts[run.run_id])
                sig_runs.setdefault(sig, set()).add(run.run_id)

    flaky_infos = compute_flakiness(all_runs, flip_threshold=flip_threshold)
    flaky = sorted((f for f in flaky_infos.values() if f.is_flaky), key=lambda f: (-f.score, f.test_id))
    quarantine = quarantine_list(flaky_infos, min_score=quarantine_score)
    flaky_ids = {f.test_id for f in flaky}

    grouped: dict[str, list[tuple[TestResult, Category, bool]]] = {}
    new_failures: list[dict] = []
    known_failures: list[dict] = []
    for r in current.values():
        if not r.status.is_failure:
            continue
        sig = signature_for(r.message, r.stack_trace)
        cat = categorize(r)
        mine = run_ts.get(r.run_id or "", _ts(r.timestamp))
        known = bool(baseline and baseline.is_known(r.test_id, sig)) or any(
            t < mine for t in failed_before.get((r.test_id, sig), []))
        cid = hashlib.sha1(sig.encode("utf-8")).hexdigest()[:10]
        entry = {
            "test_id": r.test_id, "name": r.name, "suite": r.suite, "file": r.file,
            "status": r.status.value, "category": cat.value, "signature": sig, "cluster_id": cid,
            "message": r.message, "run_id": r.run_id, "is_flaky": r.test_id in flaky_ids,
            "quarantined": bool(baseline and baseline.is_quarantined(r.test_id)),
            "attachments": r.attachments, "source_format": r.source_format,
        }
        (known_failures if known else new_failures).append(entry)
        grouped.setdefault(sig, []).append((r, cat, not known))

    clusters: list[Cluster] = []
    for sig, members in grouped.items():
        first, cat, _ = members[0]
        is_flaky_cluster = all(m[0].test_id in flaky_ids for m in members)
        owner = suspected_owner(cat, first, is_flaky=is_flaky_cluster)
        is_new = any(m[2] for m in members)
        runs_affected = len(sig_runs.get(sig, set()))
        impact = len(members) * 3 + runs_affected + (5 if is_new else 0) + _CATEGORY_WEIGHT[cat]
        clusters.append(Cluster(
            id=hashlib.sha1(sig.encode("utf-8")).hexdigest()[:10],
            signature=sig,
            category=cat.value,
            suspected_owner=owner,
            next_steps=next_steps(cat),
            test_ids=[m[0].test_id for m in members],
            tests=[{"test_id": m[0].test_id, "name": m[0].name, "suite": m[0].suite, "file": m[0].file,
                    "status": m[0].status.value, "is_new": m[2], "is_flaky": m[0].test_id in flaky_ids,
                    "attachments": m[0].attachments} for m in members],
            occurrences=len(members),
            runs_affected=runs_affected,
            impact=impact,
            is_new=is_new,
            sample_message=first.message,
            sample_stack=first.stack_trace,
            suites=sorted({m[0].suite for m in members}),
            formats=sorted({m[0].source_format or "unknown" for m in members}),
            flaky_members=[m[0].test_id for m in members if m[0].test_id in flaky_ids],
        ))
    clusters.sort(key=lambda c: (-c.impact, c.signature))

    counts = _counts(list(current.values()))
    summary = {
        "tests": counts["total"],
        "passed": counts["passed"],
        "failed": counts["failed"],
        "error": counts["error"],
        "skipped": counts["skipped"],
        "flaky": counts["flaky"],
        "pass_rate": _pass_rate(counts),
        "runs_analyzed": len(runs),
        "history_runs": len(history),
        "new_failures": len(new_failures),
        "known_failures": len(known_failures),
        "clusters": len(clusters),
        "flaky_tests": len(flaky),
        "quarantine": len(quarantine),
        "categories": _category_counts(clusters),
        "formats": sorted({r.source_format or "unknown" for r in current.values()}),
        "latest_commit": next((r.commit for r in reversed(sorted(runs, key=lambda r: _ts(r.timestamp)))
                               if r.commit), None),
    }
    trends = []
    for run in all_runs:
        c = run.counts()
        trends.append({"run_id": run.run_id, "timestamp": run.timestamp, "commit": run.commit,
                       "counts": c, "pass_rate": _pass_rate(c), "is_input": run.run_id in input_ids})
    return Analysis(
        generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        summary=summary,
        runs=[r.to_dict(include_results=False) for r in runs],
        clusters=clusters,
        new_failures=sorted(new_failures, key=lambda f: f["test_id"]),
        known_failures=sorted(known_failures, key=lambda f: f["test_id"]),
        flaky=flaky,
        quarantine=quarantine,
        trends=trends,
        current=list(current.values()),
    )


def _category_counts(clusters: list[Cluster]) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in clusters:
        out[c.category] = out.get(c.category, 0) + c.occurrences
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))
