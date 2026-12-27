"""Baseline file: known failures (by test id or signature) and a quarantine list.

Format (JSON):
    {
      "version": 1,
      "created": "2026-12-27T09:00:00+00:00",
      "known_failures": [{"test_id": "...", "signature": "...", "category": "..."}],
      "quarantine": ["test id", ...]
    }
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .categorize import categorize
from .model import Run
from .signature import signature_for


class BaselineError(Exception):
    pass


class Baseline:
    def __init__(self, known_failures: list[dict] | None = None, quarantine: list[str] | None = None,
                 created: str | None = None):
        self.known_failures = known_failures or []
        self.quarantine = list(quarantine or [])
        self.created = created or datetime.now(timezone.utc).isoformat()
        self._ids = {k.get("test_id") for k in self.known_failures if k.get("test_id")}
        self._sigs = {k.get("signature") for k in self.known_failures if k.get("signature")}

    @classmethod
    def from_runs(cls, runs: list[Run], quarantine: list[str] | None = None) -> "Baseline":
        latest: dict[str, dict] = {}
        for run in runs:
            for r in run.results:
                if r.status.is_failure:
                    latest[r.test_id] = {
                        "test_id": r.test_id,
                        "signature": signature_for(r.message, r.stack_trace),
                        "category": categorize(r).value,
                    }
                else:
                    latest.pop(r.test_id, None)
        return cls(sorted(latest.values(), key=lambda k: k["test_id"]), quarantine)

    @classmethod
    def load(cls, path: str | Path) -> "Baseline":
        path = Path(path)
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise BaselineError(f"baseline file not found: {path}") from exc
        except (OSError, json.JSONDecodeError) as exc:
            raise BaselineError(f"cannot read baseline {path}: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("known_failures", []), list):
            raise BaselineError(f"{path}: not a runsense baseline file")
        return cls(data.get("known_failures", []), data.get("quarantine", []), data.get("created"))

    def to_dict(self) -> dict:
        return {"version": 1, "created": self.created, "known_failures": self.known_failures,
                "quarantine": self.quarantine}

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")

    def is_known(self, test_id: str, signature: str | None) -> bool:
        return test_id in self._ids or (signature is not None and signature in self._sigs)

    def is_quarantined(self, test_id: str) -> bool:
        return test_id in self.quarantine
