import json
import subprocess
import sys

import pytest

from conftest import PARSERS, RUNS, ROOT

from runsense.cli import main

LATEST = str(RUNS / "ci-1046")
EGG = str(RUNS / "eggplant")


def test_analyze_writes_all_report_formats(tmp_path, capsys):
    code = main(["analyze", "--results", str(RUNS), "--html", str(tmp_path / "r.html"),
                 "--json", str(tmp_path / "r.json"), "--md", str(tmp_path / "r.md")])
    assert code == 0
    out = capsys.readouterr().out
    assert "clusters" in out.lower()
    assert (tmp_path / "r.html").read_text(encoding="utf-8").startswith("<!DOCTYPE html>")
    data = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert data["summary"]["runs_analyzed"] == 6
    assert (tmp_path / "r.md").read_text(encoding="utf-8").startswith("## ")


def test_gate_fails_with_new_failures(capsys):
    code = main(["gate", "--results", LATEST, "--max-new-failures", "0"])
    assert code == 1
    assert "gate FAILED" in capsys.readouterr().out


def test_gate_passes_against_baseline_of_same_run(tmp_path):
    base = tmp_path / "baseline.json"
    assert main(["baseline", "--results", LATEST, "--output", str(base)]) == 0
    assert main(["gate", "--results", LATEST, "--baseline", str(base), "--max-new-failures", "0"]) == 0


def test_gate_with_history_and_ignore_flaky(tmp_path, capsys):
    db = tmp_path / "h.db"
    older = [str(RUNS / f"ci-104{i}") for i in range(1, 6)]
    assert main(["ingest", "--results", *older, EGG, "--db", str(db)]) == 0
    base = tmp_path / "baseline.json"
    assert main(["baseline", "--results", str(RUNS / "ci-1045"), "--output", str(base)]) == 0
    capsys.readouterr()
    code = main(["gate", "--results", LATEST, "--baseline", str(base), "--db", str(db),
                 "--max-new-failures", "0", "--json", str(tmp_path / "gate.json")])
    assert code == 1
    gate = json.loads((tmp_path / "gate.json").read_text(encoding="utf-8"))["gate"]
    blocking = {f["test_id"] for f in gate["blocking"]}
    assert "tests.api.test_orders.TestOrders::test_order_total_includes_shipping" in blocking
    assert "search.spec.ts::finds mugs [chromium]" in blocking
    # refundsPartialAmount is flaky but failed before, so it is known rather than new
    assert "com.larkspur.payments.PaymentGatewayTest::refundsPartialAmount" not in blocking
    # test_reindex_catalog is new (different failure mode) and flaky (PPEPPF, 3 flips)
    reindex = "tests/test_indexer.py::TestIndexer::test_reindex_catalog"
    assert reindex in blocking and len(blocking) == 6
    args = ["gate", "--results", LATEST, "--baseline", str(base), "--db", str(db), "--max-new-failures", "5"]
    assert main(args) == 1
    assert main(args + ["--ignore-flaky"]) == 0


def test_gate_usage_and_parse_errors_exit_2(tmp_path, capsys):
    assert main(["gate", "--results", str(tmp_path / "missing-*.xml")]) == 2
    bad = tmp_path / "bad.xml"
    bad.write_text("<testsuite>", encoding="utf-8")
    assert main(["gate", "--results", str(bad)]) == 2
    assert main(["gate", "--results", LATEST, "--baseline", str(tmp_path / "nope.json")]) == 2
    with pytest.raises(SystemExit) as exc:
        main(["gate"])  # --results is required
    assert exc.value.code == 2
    assert main(["gate", "--results", LATEST, "--max-new-failures", "-1"]) == 2


def test_flaky_command_outputs_quarantine_list(tmp_path, capsys):
    out = tmp_path / "quarantine.json"
    assert main(["flaky", "--results", str(RUNS), "--output", str(out)]) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    ids = [q["test_id"] for q in data["quarantine"]]
    assert "com.larkspur.payments.PaymentGatewayTest::refundsPartialAmount" in ids
    assert "checkout.spec.ts::Checkout > guest can pay with card [chromium]" in ids
    assert "com.larkspur.cart.CartServiceTest::addsItemToEmptyCart" not in ids
    printed = capsys.readouterr().out
    assert "refundsPartialAmount" in printed


def test_flaky_quarantine_text_format(tmp_path):
    out = tmp_path / "quarantine.txt"
    assert main(["flaky", "--results", str(RUNS), "--output", str(out)]) == 0
    lines = out.read_text(encoding="utf-8").splitlines()
    assert "com.larkspur.payments.PaymentGatewayTest::refundsPartialAmount" in lines


def test_llm_summary_without_key_is_a_warning_not_a_crash(monkeypatch, capsys, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert main(["analyze", "--results", str(PARSERS / "junit_surefire.xml"), "--llm-summary"]) == 0
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_console_script_entry_point_runs():
    proc = subprocess.run([sys.executable, "-m", "runsense", "gate", "--results", LATEST],
                          capture_output=True, text=True, cwd=ROOT, timeout=120)
    assert proc.returncode == 1, proc.stderr
    assert "gate FAILED" in proc.stdout
    proc = subprocess.run([sys.executable, "-m", "runsense", "--version"], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0 and "0.1.0" in proc.stdout
