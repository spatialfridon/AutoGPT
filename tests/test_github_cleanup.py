"""Checks that the upstream GitHub workflows and templates are removed."""

from pathlib import Path

import pytest

GITHUB = Path(__file__).resolve().parents[1] / ".github"
UPSTREAM_WORKFLOWS = [
    "autogpt-ci",
    "autogpt-docker-ci",
    "autogpt-docker-release",
    "autogpt-docker-cache-clean",
    "autogpts-ci",
    "benchmark-ci",
    "benchmark_publish_package",
    "benchmarks",
    "build-frontend",
    "close-stale-issues",
    "pr-label",
    "repo-stats",
]
PIPELINE_WORKFLOWS = [
    "tests",
    "dev-agent",
    "review-agent",
    "qa-agent",
    "devops-agent",
    "designer-agent",
    "owner-approval",
    "jira-sync",
    "pages",
    "pages-preview",
    "people-data",
    "flood-data",
]

pytestmark = pytest.mark.skipif(not GITHUB.is_dir(), reason=".github not available")


@pytest.mark.parametrize("name", UPSTREAM_WORKFLOWS)
def test_upstream_workflow_deleted(name):
    assert not (GITHUB / "workflows" / (name + ".yml")).exists()


@pytest.mark.parametrize("name", PIPELINE_WORKFLOWS)
def test_pipeline_workflow_kept(name):
    assert (GITHUB / "workflows" / (name + ".yml")).is_file()


def test_only_pipeline_workflows_remain():
    found = {p.stem for p in (GITHUB / "workflows").iterdir()}
    assert found == set(PIPELINE_WORKFLOWS)


def test_scripts_dir_deleted():
    assert not (GITHUB / "workflows" / "scripts").exists()


def test_issue_templates_deleted():
    assert not (GITHUB / "ISSUE_TEMPLATE").exists()


def test_codeowners_only_owner():
    lines = [
        ln.split()
        for ln in (GITHUB / "CODEOWNERS").read_text().splitlines()
        if ln.strip() and not ln.lstrip().startswith("#")
    ]
    assert lines
    owners = {o for ln in lines for o in ln[1:]}
    assert owners == {"@spatialfridon"}


def test_pr_template_matches_pipeline():
    text = (GITHUB / "PULL_REQUEST_TEMPLATE.md").read_text()
    for heading in (
        "### Ticket",
        "### Changes",
        "### Acceptance criteria",
        "### Tests",
    ):
        assert heading in text
    assert "./run-tests.sh" in text


def test_no_references_to_deleted_scripts():
    for p in (GITHUB / "workflows").glob("*.yml"):
        assert "workflows/scripts" not in p.read_text()
