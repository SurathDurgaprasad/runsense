import json

import pytest

from helpers import make_run

from runsense.baseline import Baseline, BaselineError
from runsense.history import HistoryStore
from runsense.model import Status


def test_history_store_round_trip_and_upsert(tmp_path):
    db = tmp_path / "h" / "history.db"
    with HistoryStore(db) as store:
        store.add_runs([make_run(1, {"a::x": "P", "a::y": "F"}), make_run(2, {"a::x": "F"})])
        # re-ingesting the same run id replaces it instead of duplicating
        store.add_runs([make_run(2, {"a::x": "P"})])
    with HistoryStore(db) as store:
        runs = store.runs()
        assert [r.run_id for r in runs] == ["run-1", "run-2"]
        assert runs[0].commit == "c1"
        assert {r.test_id: r.status for r in runs[0].results} == {"a::x": Status.PASSED, "a::y": Status.FAILED}
        assert [r.status for r in runs[1].results] == [Status.PASSED]
        assert runs[0].results[1].message.startswith("AssertionError")
        assert [r.run_id for r in store.runs(exclude={"run-1"})] == ["run-2"]
        assert [r.run_id for r in store.runs(limit=1)] == ["run-2"]
        assert store.count() == 2


def test_baseline_from_runs_and_known_checks(tmp_path):
    run = make_run(1, {"a::x": "F", "a::y": "P"}, messages={"a::x": "Timeout 500ms exceeded"})
    base = Baseline.from_runs([run], quarantine=["a::q"])
    path = tmp_path / "baseline.json"
    base.save(path)
    data = json.loads(path.read_text())
    assert data["version"] == 1 and data["known_failures"][0]["test_id"] == "a::x"
    loaded = Baseline.load(path)
    assert loaded.is_known("a::x", "whatever")
    assert loaded.is_known("a::other", loaded.known_failures[0]["signature"])
    assert not loaded.is_known("a::y", "assertionerror: nope")
    assert loaded.is_quarantined("a::q")


def test_baseline_load_errors(tmp_path):
    with pytest.raises(BaselineError):
        Baseline.load(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(BaselineError):
        Baseline.load(bad)
