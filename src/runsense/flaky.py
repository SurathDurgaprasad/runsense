"""Flakiness scoring across runs.

A test is flaky when any of these hold:
  * it passed after a retry in some run (Playwright "flaky", Surefire
    flakyFailure, pytest-rerunfailures) - ``retry_passes``;
  * it both passed and failed on the same commit + config - ``mixed_groups``;
  * it flips between pass and fail at least ``MIN_FLIPS`` (3) times, at a rate
    (flips divided by transitions) of at least ``flip_threshold``. One
    transition is a regression or a fix; a single fail-then-recover blip (two
    flips) is usually an infrastructure incident and is left to clustering.

score = max(flip component, retry_passes / runs, mixed_groups / groups with 2+ runs),
in [0, 1]. Skipped results are ignored.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime

from .model import Run, Status

DEFAULT_FLIP_THRESHOLD = 0.3
DEFAULT_QUARANTINE_SCORE = 0.2
MIN_FLIPS = 3


@dataclass
class FlakyInfo:
    test_id: str
    name: str
    suite: str
    runs: int = 0
    passes: int = 0
    failures: int = 0
    flips: int = 0
    flip_rate: float = 0.0
    retry_passes: int = 0
    mixed_groups: int = 0
    score: float = 0.0
    is_flaky: bool = False
    last_status: str | None = None
    reasons: list[str] = field(default_factory=list)
    history: str = ""  # e.g. "PPFKP" oldest -> newest

    def to_dict(self) -> dict:
        return asdict(self)


def _ts(run: Run) -> datetime:
    return datetime.fromisoformat(run.timestamp) if run.timestamp else datetime.min


def compute_flakiness(runs: list[Run], flip_threshold: float = DEFAULT_FLIP_THRESHOLD) -> dict[str, FlakyInfo]:
    ordered = sorted(runs, key=_ts)
    infos: dict[str, FlakyInfo] = {}
    outcomes: dict[str, list[str]] = {}
    groups: dict[str, dict[tuple, set[str]]] = {}
    for run in ordered:
        for r in run.results:
            info = infos.get(r.test_id)
            if info is None:
                info = infos[r.test_id] = FlakyInfo(test_id=r.test_id, name=r.name, suite=r.suite)
            info.last_status = r.status.value
            if r.status == Status.SKIPPED:
                info.history += "S"
                continue
            passed = r.status.is_pass
            letter = "K" if r.status == Status.FLAKY else ("P" if passed else "F")
            info.history += letter
            outcomes.setdefault(r.test_id, []).append("P" if passed else "F")
            info.runs += 1
            if passed:
                info.passes += 1
            else:
                info.failures += 1
            if r.status == Status.FLAKY or (passed and r.retries > 0):
                info.retry_passes += 1
            if run.commit:
                key = (run.commit, run.config)
                groups.setdefault(r.test_id, {}).setdefault(key, set()).add("P" if passed else "F")

    for tid, info in infos.items():
        seq = outcomes.get(tid, [])
        info.flips = sum(1 for a, b in zip(seq, seq[1:]) if a != b)
        info.flip_rate = round(info.flips / (len(seq) - 1), 3) if len(seq) > 1 else 0.0
        test_groups = groups.get(tid, {})
        info.mixed_groups = sum(1 for g in test_groups.values() if len(g) == 2)
        multi = _multi_run_groups(ordered, tid)
        flip_component = info.flip_rate if info.flips >= MIN_FLIPS else 0.0
        retry_component = info.retry_passes / info.runs if info.runs else 0.0
        mixed_component = info.mixed_groups / multi if multi else 0.0
        info.score = round(max(flip_component, retry_component, mixed_component), 3)
        if info.retry_passes:
            info.reasons.append(f"passed after retry in {info.retry_passes} of {info.runs} runs")
        if info.mixed_groups:
            info.reasons.append(f"passed and failed on the same commit/config ({info.mixed_groups}x)")
        if info.flips >= MIN_FLIPS and info.flip_rate >= flip_threshold:
            info.reasons.append(f"{info.flips} pass/fail flips over {len(seq)} runs (rate {info.flip_rate:.2f})")
        info.is_flaky = bool(info.reasons)
        if not info.is_flaky:
            # below the flip threshold: keep the flip rate as an early-warning score
            info.score = round(flip_component, 3)
    return infos


def _multi_run_groups(runs: list[Run], test_id: str) -> int:
    counts: dict[tuple, int] = {}
    for run in runs:
        if not run.commit:
            continue
        for r in run.results:
            if r.test_id == test_id and r.status != Status.SKIPPED:
                key = (run.commit, run.config)
                counts[key] = counts.get(key, 0) + 1
    return sum(1 for c in counts.values() if c >= 2)


def quarantine_list(infos: dict[str, FlakyInfo], min_score: float = DEFAULT_QUARANTINE_SCORE) -> list[FlakyInfo]:
    """Flaky tests at or above ``min_score``, most flaky first."""
    picked = [i for i in infos.values() if i.is_flaky and i.score >= min_score]
    return sorted(picked, key=lambda i: (-i.score, -i.retry_passes, i.test_id))
