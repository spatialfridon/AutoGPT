"""QA tests for AGPT-4: smoke env, health-check script, docs and CI job."""
import os
import re
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
ENV_FILE = ROOT / "ops" / "smoke.env.example"
SCRIPT = ROOT / "scripts" / "health-check.sh"
DOC = ROOT / "docs" / "ops" / "health-check.md"
WORKFLOW = ROOT / ".github" / "workflows" / "health-check.yml"


def _env_vars():
    out = {}
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            out[key] = value
    return out


def test_ac1_env_example_has_dummy_key():
    assert _env_vars()["OPENAI_API_KEY"] == "sk-dummy"


def test_ac1_env_example_has_no_real_secrets():
    text = ENV_FILE.read_text()
    assert not re.search(r"sk-(?!dummy)[A-Za-z0-9]{10,}", text)
    assert not re.search(r"(ghp_|github_pat_|sk-ant-)", text)


def test_ac1_env_example_lists_several_variables():
    assert len(_env_vars()) >= 3


def test_ac2_script_exists_executable_strict():
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK)
    assert "set -euo pipefail" in SCRIPT.read_text()


def test_ac2_script_covers_all_checks():
    text = SCRIPT.read_text()
    for needle in ("3, 10", "poetry", "import autogpt", "pytest"):
        assert needle in text
    test_rel = re.search(r'TEST_FILE="([^"]+)"', text).group(1)
    assert (ROOT / "autogpts" / "autogpt" / test_rel).is_file()


def _run(env_extra=None):
    env = {**os.environ, **(env_extra or {})}
    return subprocess.run(
        ["bash", str(SCRIPT)], capture_output=True, text=True, env=env, timeout=600
    )


def test_ac2_script_success_exit_zero_one_line():
    result = _run()
    assert result.returncode == 0, result.stdout + result.stderr
    lines = result.stdout.strip().splitlines()
    assert len(lines) == 1
    assert lines[0].startswith("health-check: OK")


def test_ac2_script_failure_exit_nonzero():
    result = _run({"PYTHON": "false"})
    assert result.returncode != 0
    lines = result.stdout.strip().splitlines()
    assert len(lines) == 1
    assert "FAILED" in lines[0] and "python3.10" in lines[0]


def test_ac2_script_missing_interpreter_fails():
    assert _run({"PYTHON": "/nonexistent/python"}).returncode != 0


def test_ac3_doc_covers_checks():
    text = DOC.read_text()
    assert "health-check.sh" in text
    for check in ("python3.10", "poetry", "autogpt-import", "unit-test"):
        assert check in text


def test_ac4_workflow_job_on_prs_into_develop():
    wf = yaml.safe_load(WORKFLOW.read_text())
    triggers = wf.get("on", wf.get(True))
    assert triggers["pull_request"]["branches"] == ["develop"]
    job = wf["jobs"]["health-check"]
    assert any("health-check.sh" in s.get("run", "") for s in job["steps"])
    py = [s for s in job["steps"] if "setup-python" in s.get("uses", "")]
    assert str(py[0]["with"]["python-version"]) == "3.10"


def test_ac5_no_application_code_changed():
    base = subprocess.run(
        ["git", "merge-base", "HEAD", "origin/develop"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    if base.returncode != 0:
        pytest.skip("origin/develop not available")
    diff = subprocess.run(
        ["git", "diff", "--name-only", base.stdout.strip(), "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert not [f for f in diff if f.startswith("autogpts/autogpt/autogpt/")]
