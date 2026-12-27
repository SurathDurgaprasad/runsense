import json
from pathlib import Path
import pytest

mcp = pytest.importorskip("mcp")
from runsense.mcp_server import analyse_paths  # noqa: E402

FX = Path(__file__).parent / "fixtures"


def test_mcp_tool_function_returns_compact_json():
    out = json.loads(analyse_paths([str(FX / "junit_basic.xml"), str(FX / "pytest_report.json")]))
    assert out["summary"]["runs"] == 2
    assert out["clusters"] and "suggested_fix" in out["clusters"][0]
