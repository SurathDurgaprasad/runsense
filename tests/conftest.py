from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "fixtures"
PARSERS = FIXTURES / "parsers"
RUNS = FIXTURES / "runs"


@pytest.fixture
def parsers_dir() -> Path:
    return PARSERS


@pytest.fixture
def runs_dir() -> Path:
    return RUNS
