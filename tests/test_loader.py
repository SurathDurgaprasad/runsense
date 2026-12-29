import pytest

from runsense.loader import expand_paths, load_runs
from runsense.parsers import ParseError


def test_glob_expansion_and_directory_recursion(parsers_dir):
    files = expand_paths([str(parsers_dir / "*.xml")])
    assert {f.name for f in files} == {"junit_surefire.xml", "junit_pytest.xml", "junit_nested.xml"}
    eggs = expand_paths([str(parsers_dir / "eggplant")])
    # LogFile.txt files referenced from a RunHistory.csv are not loaded twice
    assert sorted(f.name for f in eggs) == ["RunHistory.csv", "RunHistory.csv"]


def test_glob_matching_nothing_is_an_error(tmp_path):
    with pytest.raises(ParseError):
        expand_paths([str(tmp_path / "nope-*.xml")])


def test_runs_with_same_id_are_merged(parsers_dir):
    runs = load_runs([str(parsers_dir / "junit_surefire.xml"), str(parsers_dir / "playwright_report.json"),
                      str(parsers_dir / "pytest_report.json")])
    assert [r.run_id for r in runs] == ["ci-2001"]
    assert len(runs[0].results) == 6 + 5 + 6
    assert runs[0].commit == "4be1f0c"


def test_files_without_run_id_share_one_invocation_run(parsers_dir):
    runs = load_runs([str(parsers_dir / "junit_nested.xml")])
    assert len(runs) == 1 and runs[0].run_id.startswith("local-")
    assert all(r.run_id == runs[0].run_id for r in runs[0].results)


def test_cli_overrides_apply_to_runs(parsers_dir):
    runs = load_runs([str(parsers_dir / "junit_nested.xml")], run_id="pr-77", commit="deadbee", config="win")
    assert runs[0].run_id == "pr-77" and runs[0].commit == "deadbee" and runs[0].config == "win"
    assert runs[0].results[0].run_id == "pr-77"


def test_runs_sorted_by_timestamp(parsers_dir):
    runs = load_runs([str(parsers_dir / "eggplant")])
    stamps = [r.timestamp for r in runs]
    assert stamps == sorted(stamps)


def test_globs_skip_non_result_files(tmp_path, parsers_dir):
    import shutil
    shutil.copy(parsers_dir / "junit_nested.xml", tmp_path / "a.xml")
    (tmp_path / "screenshot.png").write_bytes(b"\x89PNG")
    files = expand_paths([str(tmp_path / "*")])
    assert [f.name for f in files] == ["a.xml"]


def test_paths_are_kept_as_given_not_resolved(monkeypatch):
    # reports show these paths; an absolute path would expose the local folder layout
    from conftest import ROOT
    from runsense.loader import load_runs
    monkeypatch.chdir(ROOT)
    runs = load_runs(["fixtures/runs/ci-1045", "fixtures/runs/eggplant"])
    sources = {r.source for r in runs}
    files = {t.file for r in runs for t in r.results if t.source_format == "eggplant"}
    assert sources and all(not s.startswith(("/", str(ROOT))) and ":\\\\" not in s for s in sources)
    assert files and all(f.startswith("fixtures") for f in files)
