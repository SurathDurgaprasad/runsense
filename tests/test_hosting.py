"""Hosting files stay in step with the code: commands parse, settings exist, landing page builds."""

import importlib.util
import re
from pathlib import Path

import yaml

from runsense.cli import build_parser

ROOT = Path(__file__).resolve().parent.parent


def test_dockerfile_runs_the_upload_ui_on_port_env():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY src/ src/" in text and "USER runsense" in text
    cmd = re.search(r"^CMD \[(.*)\]$", text, re.M).group(1)
    argv = [a.strip().strip('"') for a in cmd.split(",")]
    assert argv[0] == "runsense"
    args = build_parser().parse_args(argv[1:])
    assert args.command == "serve" and args.host == "0.0.0.0"


def test_render_blueprint_matches_the_server():
    svc = yaml.safe_load((ROOT / "render.yaml").read_text(encoding="utf-8"))["services"][0]
    assert svc["dockerfilePath"] == "./Dockerfile" and svc["healthCheckPath"] == "/healthz"
    import runsense.web as web
    src = Path(web.__file__).read_text(encoding="utf-8")
    for var in svc["envVars"]:
        assert var["key"] in src, var["key"]


def test_landing_page_builds_from_the_sample_report(tmp_path):
    spec = importlib.util.spec_from_file_location("build_demo", ROOT / "demo" / "build_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    page = mod.build(tmp_path).read_text(encoding="utf-8")
    assert not re.search(r"__[A-Z_]+__", page)
    assert page.count('class="row ') == 5
    assert "gate FAILED" in page and "Larkspur" in page and "BazaarLane" not in page
    assert (tmp_path / "report.html").exists()
