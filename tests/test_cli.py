import json
import shutil
from pathlib import Path
from runsense.cli import main

FX = Path(__file__).parent / "fixtures"


def test_cli_writes_all_outputs_and_orders_runs_by_folder(tmp_path):
    (tmp_path / "run-01").mkdir(); (tmp_path / "run-02").mkdir()
    shutil.copy(FX / "junit_basic.xml", tmp_path / "run-01" / "junit.xml")
    shutil.copy(FX / "junit_basic.xml", tmp_path / "run-02" / "junit.xml")
    shutil.copy(FX / "playwright_basic.json", tmp_path / "run-02" / "pw.json")
    out = tmp_path / "out"
    code = main(["analyze", str(tmp_path / "run-01"), str(tmp_path / "run-02"), "--out", str(out), "--title", "Demo"])
    assert code == 0
    data = json.loads((out / "analysis.json").read_text())
    assert data["summary"]["runs"] == 2
    assert data["runs"] == ["run-01", "run-02"]
    assert (out / "report.html").read_text().startswith("<!DOCTYPE html>")
    assert "Demo" in (out / "standup.md").read_text()


def test_cli_fail_on_new_returns_nonzero_for_ci_gate(tmp_path):
    (tmp_path / "run-01").mkdir(); (tmp_path / "run-02").mkdir()
    (tmp_path / "run-01" / "j.xml").write_text('<testsuite><testcase classname="a" name="t"/></testsuite>')
    (tmp_path / "run-02" / "j.xml").write_text('<testsuite><testcase classname="a" name="t"><failure message="AssertionError: x"/></testcase></testsuite>')
    code = main(["analyze", str(tmp_path / "run-01"), str(tmp_path / "run-02"), "--out", str(tmp_path / "o"), "--fail-on-new"])
    assert code == 3
