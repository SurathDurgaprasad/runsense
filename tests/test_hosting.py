"""Hosting files stay in step with the code: commands parse, settings exist, landing page builds."""

import importlib.util
import re
from pathlib import Path

import yaml

from runsense.cli import build_parser

ROOT = Path(__file__).resolve().parent.parent


def test_dockerfile_runs_the_upload_ui_for_spaces():
    text = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY src/ src/" in text and "--uid 1000" in text and "USER user" in text
    assert "EXPOSE 7860" in text and '".[llm]"' in text
    assert not re.search(r"(?im)^(ENV|ARG).*(KEY|TOKEN|SECRET)", text)
    cmd = re.search(r'^CMD \["sh", "-c", "exec (.*)"\]$', text, re.M).group(1)
    assert '${PORT:-7860}' in cmd
    argv = cmd.replace('\\"${PORT:-7860}\\"', "7860").split()
    assert argv[0] == "runsense"
    args = build_parser().parse_args(argv[1:])
    assert args.command == "serve" and args.host == "0.0.0.0" and args.port == 7860


def test_space_readme_front_matter():
    text = (ROOT / "hf-space" / "README.md").read_text(encoding="utf-8")
    front = yaml.safe_load(text.split("---")[1])
    for key in ("title", "emoji", "colorFrom", "colorTo", "short_description"):
        assert front[key], key
    assert front["sdk"] == "docker" and front["app_port"] == 7860
    assert front["pinned"] is False and front["license"] == "mit"
    assert len(front["short_description"]) <= 60


def test_workflows():
    wf = ROOT / ".github" / "workflows"
    pages = yaml.safe_load((wf / "pages.yml").read_text(encoding="utf-8"))
    assert pages["permissions"] == {"contents": "read", "pages": "write", "id-token": "write"}
    assert "!github.event.repository.private" in pages["jobs"]["deploy"]["if"]
    text = (wf / "pages.yml").read_text(encoding="utf-8")
    for action in ("actions/configure-pages@v5", "actions/upload-pages-artifact@v3", "actions/deploy-pages@v4"):
        assert action in text
    hf = (wf / "deploy-hf-space.yml").read_text(encoding="utf-8")
    trigger = yaml.safe_load(hf)[True]  # YAML 1.1 reads the key "on" as True
    assert list(trigger) == ["workflow_dispatch"]
    assert "secrets.HF_TOKEN" in hf and "vars.HF_SPACE" in hf and "hf-space/README.md" in hf


def test_no_paid_hosting_config_left():
    for name in ("render.yaml", "wrangler.toml", "fly.toml", "app.yaml"):
        assert not (ROOT / name).exists(), name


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
