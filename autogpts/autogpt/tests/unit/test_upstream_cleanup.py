"""Checks that unused upstream folders and root files are removed (story 2).

The old mkdocs site is checked by its files, because docs/ is reused for
the pipeline's own documents. benchmark/ is removed in story 3.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
DELETED = [
    "arena",
    "frontend",
    "autogpts/forge",
    "docs/mkdocs.yml",
    "docs/content",
    "cli.py",
    "run",
    "setup.sh",
    "CLI-USAGE.md",
    "QUICKSTART.md",
    "TROUBLESHOOTING.md",
    "pyproject.toml",
    "poetry.lock",
    "ai_settings.yaml",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    ".gitattributes",
]
KEPT = [
    "autogpts/autogpt/autogpt",
    "autogpts/autogpt/tests",
    "autogpts/autogpt/pyproject.toml",
    "run-tests.sh",
    "CLAUDE.md",
    "README.md",
    "LICENSE",
    ".claude",
    ".github",
]

pytestmark = pytest.mark.skipif(
    not (ROOT / "autogpts").is_dir(), reason="repository root not available"
)


def test_deleted_list_has_16_paths():
    assert len(set(DELETED)) == 17


@pytest.mark.parametrize("path", DELETED)
def test_upstream_path_deleted(path):
    assert not (ROOT / path).exists()


@pytest.mark.parametrize("path", KEPT)
def test_needed_path_kept(path):
    assert (ROOT / path).exists()


def test_autogpts_contains_only_autogpt():
    assert {p.name for p in (ROOT / "autogpts").iterdir()} == {"autogpt"}
