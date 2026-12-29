"""Expand paths/globs, parse every file and merge results into runs."""

from __future__ import annotations

import glob
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .model import Run
from .parsers import ParseError, parse_file

RESULT_SUFFIXES = {".xml", ".json", ".csv"}


def _is_candidate(path: Path) -> bool:
    if path.suffix.lower() in RESULT_SUFFIXES:
        return True
    return path.name.lower() == "logfile.txt"


def expand_paths(patterns: list[str]) -> list[Path]:
    """Expand files, directories (recursive) and globs into result files.

    Eggplant LogFile.txt files sitting under a script folder that has a
    RunHistory.csv are skipped: the CSV parser already reads them.
    """
    found: list[Path] = []
    for pattern in patterns:
        p = Path(pattern)
        if p.is_file():
            matches = [p]
        elif p.is_dir():
            matches = sorted(x for x in p.rglob("*") if x.is_file() and _is_candidate(x))
        else:
            matches = sorted(Path(m) for m in glob.glob(pattern, recursive=True)
                             if Path(m).is_file() and _is_candidate(Path(m)))
            if not matches:
                raise ParseError(f"no result files match {pattern!r}")
        found.extend(matches)
    unique = list(dict.fromkeys(m.resolve() for m in found))
    csv_dirs = {m.parent for m in unique if m.name.lower() == "runhistory.csv"}
    result = []
    for m in unique:
        if m.name.lower() == "logfile.txt" and any(d in m.parents for d in csv_dirs):
            continue
        result.append(m)
    if not result:
        raise ParseError(f"no result files found in {patterns!r}")
    return result


def _earliest(a: str | None, b: str | None) -> str | None:
    if a and b:
        return min(a, b, key=lambda s: datetime.fromisoformat(s))
    return a or b


def load_runs(
    patterns: list[str],
    run_id: str | None = None,
    commit: str | None = None,
    branch: str | None = None,
    config: str | None = None,
) -> list[Run]:
    """Parse every file and merge results that share a run id.

    Files without a run id (and no ``run_id`` override) are treated as one
    run for this invocation, e.g. sharded JUnit files from a single CI job.
    """
    parsed = (run for path in expand_paths(patterns) for run in parse_file(path))
    return merge_runs(parsed, run_id=run_id, commit=commit, branch=branch, config=config)


def merge_runs(
    parsed: Iterable[Run],
    run_id: str | None = None,
    commit: str | None = None,
    branch: str | None = None,
    config: str | None = None,
) -> list[Run]:
    """Merge parsed runs that share a run id; oldest first. Used by the CLI and the upload UI."""
    local_id = "local-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    merged: dict[str, Run] = {}
    for run in parsed:
        rid = run_id or run.run_id or local_id
        target = merged.get(rid)
        if target is None:
            target = merged[rid] = Run(run_id=rid, timestamp=run.timestamp, commit=run.commit,
                                       branch=run.branch, config=run.config, source=run.source)
        else:
            target.timestamp = _earliest(target.timestamp, run.timestamp)
            target.commit = target.commit or run.commit
            target.branch = target.branch or run.branch
            target.config = target.config or run.config
        for r in run.results:
            r.run_id = rid
            r.timestamp = r.timestamp or run.timestamp
        target.results.extend(run.results)
    for run in merged.values():
        if commit:
            run.commit = commit
        if branch:
            run.branch = branch
        if config:
            run.config = config
        if run.timestamp is None:
            run.timestamp = datetime.now(timezone.utc).isoformat()
    return sorted(merged.values(), key=lambda r: datetime.fromisoformat(r.timestamp))
