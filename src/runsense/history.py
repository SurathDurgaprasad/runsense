"""Local SQLite history store of past runs (no server, one file)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .model import Run, Status, TestResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    timestamp TEXT,
    commit_sha TEXT,
    branch TEXT,
    config TEXT,
    source TEXT
);
CREATE TABLE IF NOT EXISTS results (
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    test_id TEXT NOT NULL,
    name TEXT,
    suite TEXT,
    file TEXT,
    status TEXT NOT NULL,
    duration REAL,
    message TEXT,
    stack_trace TEXT,
    retries INTEGER,
    timestamp TEXT,
    attachments TEXT,
    source_format TEXT,
    phase TEXT,
    PRIMARY KEY (run_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_results_test ON results(test_id);
"""


class HistoryStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.execute("PRAGMA foreign_keys = ON")
        self.conn.executescript(SCHEMA)

    def __enter__(self) -> "HistoryStore":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        self.conn.close()

    def add_runs(self, runs: list[Run]) -> None:
        with self.conn:
            for run in runs:
                self.conn.execute("DELETE FROM results WHERE run_id = ?", (run.run_id,))
                self.conn.execute(
                    "INSERT OR REPLACE INTO runs VALUES (?, ?, ?, ?, ?, ?)",
                    (run.run_id, run.timestamp, run.commit, run.branch, run.config, run.source),
                )
                self.conn.executemany(
                    "INSERT INTO results VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (run.run_id, i, r.test_id, r.name, r.suite, r.file, r.status.value, r.duration,
                         r.message, r.stack_trace, r.retries, r.timestamp, json.dumps(r.attachments),
                         r.source_format, r.phase)
                        for i, r in enumerate(run.results)
                    ],
                )

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM runs").fetchone()[0]

    def runs(self, exclude: set[str] | None = None, limit: int | None = None) -> list[Run]:
        rows = self.conn.execute(
            "SELECT run_id, timestamp, commit_sha, branch, config, source FROM runs ORDER BY timestamp"
        ).fetchall()
        rows = [r for r in rows if not exclude or r[0] not in exclude]
        if limit is not None:
            rows = rows[-limit:]
        result = []
        for rid, ts, commit, branch, config, source in rows:
            run = Run(run_id=rid, timestamp=ts, commit=commit, branch=branch, config=config, source=source)
            for row in self.conn.execute(
                "SELECT test_id, name, suite, file, status, duration, message, stack_trace, retries, "
                "timestamp, attachments, source_format, phase FROM results WHERE run_id = ? ORDER BY seq",
                (rid,),
            ):
                (test_id, name, suite, file, status, duration, message, stack, retries, rts, att, fmt,
                 phase) = row
                run.results.append(TestResult(
                    suite=suite, test_id=test_id, name=name, status=Status(status), file=file,
                    duration=duration or 0.0, message=message, stack_trace=stack, retries=retries or 0,
                    run_id=rid, timestamp=rts, attachments=json.loads(att or "[]"), source_format=fmt,
                    phase=phase,
                ))
            result.append(run)
        return result
