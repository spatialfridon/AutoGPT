"""Follow-up hardening of the design review pipeline and its screenshot set."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "designer-agent.yml"
SHOTS = ROOT / "scripts" / "design-screenshots.py"
DEPLOYMENT = ROOT / "docs" / "ops" / "DEPLOYMENT.md"


def jobs():
    return yaml.safe_load(WORKFLOW.read_text())["jobs"]


def test_designer_prompt_has_no_bootstrap_read_from_pr_head():
    assert "git show pr/head:.claude/agents/designer.md" not in WORKFLOW.read_text()


def test_designer_may_only_add_labels_on_its_own_pr():
    text = WORKFLOW.read_text()
    review = [
        s
        for s in jobs()["design-review"]["steps"]
        if "claude_args" in s.get("with", {})
    ][0]
    args = review["with"]["claude_args"]
    assert "Bash(gh pr edit:*)" not in args
    assert (
        "Bash(gh pr edit ${{ github.event.pull_request.number }} --add-label:*)" in args
    )
    assert "Bash(gh pr edit:*)" in text  # the spec job still edits its own PR


def test_design_shots_job_uses_no_shared_pip_cache():
    for step in jobs()["design-shots"]["steps"]:
        assert "cache" not in step.get("with", {})


def test_screenshot_set_covers_striped_country_and_also_affects():
    text = SHOTS.read_text()
    assert re.search(r'^\s+"striped": """', text, re.M)
    assert re.search(r'^\s+"also-affects": """', text, re.M)
    assert "capMap.countryPlace(" in text
    assert ".also-btn" in text


def test_deployment_doc_explains_versioned_asset_links():
    text = DEPLOYMENT.read_text()
    assert "stamp-assets.py" in text
    assert "?v=" in text
