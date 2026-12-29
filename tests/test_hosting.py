"""Hosting files stay in step with the code: commands parse, settings exist, landing page builds."""

import importlib.util
import re
from pathlib import Path

import yaml

from runsense.cli import build_parser

ROOT = Path(__file__).resolve().parent.parent


def test_dockerfile_runs_the_upload_ui_on_port_env():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY src/ src/" in text and "--uid 1000" in text and "USER user" in text
    assert "EXPOSE 7860" in text and '".[llm]"' in text
    assert not re.search(r"(?im)^(ENV|ARG).*(KEY|TOKEN|SECRET)", text)
    cmd = re.search(r'^CMD \["sh", "-c", "exec (.*)"\]$', text, re.M).group(1)
    assert '${PORT:-7860}' in cmd  # Render sets PORT (usually 10000); 7860 elsewhere
    for port in ("10000", "7860"):
        argv = cmd.replace('\\"${PORT:-7860}\\"', port).split()
        assert argv[0] == "runsense"
        args = build_parser().parse_args(argv[1:])
        assert args.command == "serve" and args.host == "0.0.0.0" and args.port == int(port)


def test_render_blueprint():
    text = (ROOT / "render.yaml").read_text(encoding="utf-8")
    blueprint = yaml.safe_load(text)
    assert list(blueprint) == ["services"] and len(blueprint["services"]) == 1
    svc = blueprint["services"][0]
    allowed = {"type", "name", "runtime", "plan", "dockerfilePath", "healthCheckPath",
               "autoDeployTrigger", "envVars"}
    assert set(svc) <= allowed, set(svc) - allowed
    assert svc["type"] == "web" and svc["runtime"] == "docker" and svc["plan"] == "free"
    assert svc["autoDeployTrigger"] == "commit"
    assert (ROOT / svc["dockerfilePath"]).is_file()
    # the health check is the server's real route
    assert svc["healthCheckPath"] == "/healthz"
    web = (ROOT / "src" / "runsense" / "web.py").read_text(encoding="utf-8")
    assert 'path.startswith("/healthz")' in web
    env = {v["key"]: v for v in svc["envVars"]}
    assert env["USE_SERVER_KEY"]["value"] == "0"
    for item in env.values():
        assert set(item) == {"key", "value"} and isinstance(item["value"], str)
    assert "ANTHROPIC_API_KEY" not in env
    assert not re.search(r"(?i)(api_key|token|secret|sk-ant)", "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith("#")))


def test_workflows():
    wf = ROOT / ".github" / "workflows"
    assert sorted(p.name for p in wf.glob("*.yml")) == ["pages.yml", "tests.yml"]
    pages = yaml.safe_load((wf / "pages.yml").read_text(encoding="utf-8"))
    assert pages["permissions"] == {"contents": "read", "pages": "write", "id-token": "write"}
    assert "!github.event.repository.private" in pages["jobs"]["deploy"]["if"]
    text = (wf / "pages.yml").read_text(encoding="utf-8")
    for action in ("actions/configure-pages@v5", "actions/upload-pages-artifact@v3", "actions/deploy-pages@v4"):
        assert action in text


def test_no_other_hosting_config_left():
    for name in ("hf-space", "wrangler.toml", "fly.toml", "app.yaml"):
        assert not (ROOT / name).exists(), name
    assert not (ROOT / ".github" / "workflows" / "deploy-hf-space.yml").exists()


def test_landing_page_builds_from_the_sample_report(tmp_path):
    spec = importlib.util.spec_from_file_location("build_demo", ROOT / "demo" / "build_demo.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    page = mod.build(tmp_path).read_text(encoding="utf-8")
    assert not re.search(r"__[A-Z_]+__", page)
    assert page.count('class="row ') == 5
    assert "gate FAILED" in page and "Larkspur" in page and "BazaarLane" not in page
    assert (tmp_path / "report.html").exists()
    assert "₹" not in page and "Pricing" not in page and "Free and open source" in page
    assert "https://github.com/SurathDurgaprasad/runsense" in page
    upload = (tmp_path / "upload.html").read_text(encoding="utf-8")
    assert 'data-mode="static"' in upload and "{msg}" not in upload and "{mb}" not in upload
    # every local file the pages point at is in the site
    for page_text in (page, upload):
        for ref in re.findall(r'(?:href|src)="([^"#:]+)["#]', page_text):
            assert (tmp_path / ref).exists(), ref


def test_front_end_scripts_parse(tmp_path):
    import shutil
    import subprocess
    node = shutil.which("node")
    if not node:
        import pytest
        pytest.skip("node is not installed")
    landing = (ROOT / "demo" / "landing.html").read_text(encoding="utf-8")
    inline = re.findall(r"<script>(.*?)</script>", landing, re.S)
    assert inline
    (tmp_path / "landing.js").write_text("\n".join(inline), encoding="utf-8")
    scripts = [tmp_path / "landing.js", *sorted((ROOT / "src" / "runsense" / "static").glob("*.js"))]
    for script in scripts:
        result = subprocess.run([node, "--check", str(script)], capture_output=True, text=True)
        assert result.returncode == 0, (script.name, result.stderr)
