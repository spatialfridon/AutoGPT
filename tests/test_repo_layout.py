"""AGPT-28: the repository holds only the agent pipeline and the CAP alert map."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

REMOVED = [
    "autogpts",
    "benchmark",
    "frontend",
    "arena",
    "cli.py",
    "setup.sh",
    "run",
    "ai_settings.yaml",
    "pyproject.toml",
    "poetry.lock",
    "QUICKSTART.md",
    "CLI-USAGE.md",
    "TROUBLESHOOTING.md",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    ".gitmodules",
    ".flake8",
    "ops",
    "scripts/health-check.sh",
    "docs/ops/health-check.md",
    ".github/workflows/health-check.yml",
]

KEPT = [
    ".github/workflows",
    ".claude/agents",
    ".claude/skills",
    "CLAUDE.md",
    "docs/agents/ROLES.md",
    "LICENSE",
    "README.md",
    "run-tests.sh",
    "requirements.txt",
    "requirements-dev.txt",
]


@pytest.mark.parametrize("path", REMOVED)
def test_original_autogpt_content_removed(path):
    assert not (ROOT / path).exists()


@pytest.mark.parametrize("path", KEPT)
def test_pipeline_files_kept(path):
    assert (ROOT / path).exists()


def test_tests_live_at_top_level():
    assert (ROOT / "tests" / "test_repo_layout.py").is_file()


def test_run_tests_runs_top_level_tests():
    text = (ROOT / "run-tests.sh").read_text()
    assert "pytest tests" in text
    assert "poetry" not in text


def test_no_pipeline_file_mentions_removed_package():
    files = [ROOT / "CLAUDE.md", ROOT / "README.md", ROOT / "docs/agents/ROLES.md"]
    files += list((ROOT / ".github/workflows").glob("*.yml"))
    files += list((ROOT / ".claude").rglob("*.md"))
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert "autogpts/" not in text, f
        assert "poetry" not in text.lower(), f


def test_readme_describes_cap_alert_map():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "CAP" in text
    assert "AutoGPT 0.4.7" not in text


def test_workflow_steps_have_no_empty_with_blocks():
    import yaml

    for wf in (ROOT / ".github/workflows").glob("*.yml"):
        data = yaml.safe_load(wf.read_text())
        for job in data["jobs"].values():
            for step in job.get("steps", []):
                assert step.get("with", {}) is not None, f"{wf.name}: empty with:"
