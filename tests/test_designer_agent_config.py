"""Checks for the UI/UX designer agent: role files, workflow and gate order."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
AGENT = ROOT / ".claude" / "agents" / "designer.md"
SKILL = ROOT / ".claude" / "skills" / "ui-ux-design" / "SKILL.md"


def _workflow(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text())


def _triggers(wf: dict) -> dict:
    return wf.get("on", wf.get(True))


def test_agent_and_skill_files_exist_with_front_matter():
    assert AGENT.read_text().startswith("---\nname: designer")
    assert SKILL.read_text().startswith("---\nname: ui-ux-design")


def test_agent_limits_allowed_paths():
    text = AGENT.read_text()
    for allowed in ("docs/design/", "site/tokens.css", "site/assets/"):
        assert allowed in text
    for forbidden in ("cap_alerts/", ".github/", "tests/", ".claude/"):
        assert forbidden in text.split("## Never", 1)[1]
    assert "AI-generated images" in text


def test_skill_holds_the_design_standards():
    text = SKILL.read_text().lower()
    for phrase in (
        "dark theme first",
        "4.5 to 1",
        "3 to 1",
        "44",
        "reduced-motion",
        "empty",
        "loading",
        "error",
        "colour blindness",
    ):
        assert phrase in text, phrase


def test_workflow_spec_job_runs_only_for_design_tickets():
    wf = _workflow("designer-agent.yml")
    assert "jira-ready" in _triggers(wf)["repository_dispatch"]["types"]
    cond = wf["jobs"]["design-spec"]["if"]
    assert "repository_dispatch" in cond
    assert "contains(github.event.client_payload.labels, 'design')" in cond


def test_workflow_review_job_runs_after_code_review_on_ui_prs():
    jobs = _workflow("designer-agent.yml")["jobs"]
    shots, review = jobs["design-shots"], jobs["design-review"]
    assert "github.event.label.name == 'review-passed'" in shots["if"]
    assert "'ui'" in shots["if"]
    assert review["needs"] == "design-shots"
    steps = "\n".join(str(s) for s in shots["steps"])
    assert "scripts/build-site.sh _site" in steps
    assert "playwright install --with-deps chromium" in steps
    assert "scripts/design-screenshots.py site _site" in steps
    review_steps = "\n".join(str(s) for s in review["steps"])
    assert "design-screenshots" in review_steps
    assert review["steps"][-1]["name"] == "Gate"
    assert "design-passed" in review["steps"][-1]["run"]


def test_design_verdict_is_reset_on_new_code_but_not_on_qa_commit():
    job = _workflow("designer-agent.yml")["jobs"]["design-reset"]
    assert "synchronize" in job["if"]
    run = job["steps"][-1]["run"]
    assert "^qa:" in run and "--remove-label design-passed" in run


def test_qa_waits_for_design_review_on_ui_prs():
    job = _workflow("qa-agent.yml")["jobs"]["qa-gate"]
    assert "design-passed" in job["if"]
    wait = next(s for s in job["steps"] if s.get("name", "").startswith("Wait"))
    assert "grep -qx ui" in wait["run"] and "design-passed" in wait["run"]
    assert "exit 1" in wait["run"]


def test_developer_agent_skips_design_tickets():
    cond = _workflow("dev-agent.yml")["jobs"]["implement"]["if"]
    assert "!contains(github.event.client_payload.labels, 'design')" in cond


def test_jira_sync_reports_design_review():
    wf = _workflow("jira-sync.yml")
    assert "designer-agent" in _triggers(wf)["workflow_run"]["workflows"]


def test_screenshot_script_exists():
    script = ROOT / "scripts" / "design-screenshots.py"
    text = script.read_text()
    assert "390" in text and "1440" in text
    assert "manifest.json" in text


PR_CODE = ("pip install", "build-site.sh", "design-screenshots.py")


def test_pr_code_runs_only_in_a_read_only_job():
    jobs = _workflow("designer-agent.yml")["jobs"]
    shots = jobs["design-shots"]
    # No write permission and no OIDC token where the PR's own code runs.
    assert set(shots["permissions"].values()) == {"read"}
    assert "id-token" not in shots["permissions"]
    checkout = next(s for s in shots["steps"] if "checkout" in s.get("uses", ""))
    assert checkout["with"]["persist-credentials"] is False
    for step in shots["steps"]:
        if any(word in str(step.get("run", "")) for word in PR_CODE):
            assert "GH_TOKEN" not in step.get("env", {}), step.get("name")


def test_job_with_write_token_never_runs_pr_code():
    review = _workflow("designer-agent.yml")["jobs"]["design-review"]
    checkout = review["steps"][0]
    assert "base.sha" in checkout["with"]["ref"]
    assert checkout["with"]["persist-credentials"] is False
    for step in review["steps"]:
        run = str(step.get("run", ""))
        assert not any(word in run for word in PR_CODE), step.get("name")
    names = next(s for s in review["steps"] if s.get("name", "").startswith("Check"))
    assert "[a-z0-9-]+" in names["run"]


def test_screenshot_push_leaves_no_token_on_disk():
    review = _workflow("designer-agent.yml")["jobs"]["design-review"]
    publish = next(s for s in review["steps"] if s.get("id") == "publish")["run"]
    assert "x-access-token:${GH_TOKEN}@" not in publish
    assert "http.extraheader" in publish
    assert "trap 'rm -rf \"$work\"' EXIT" in publish


def test_published_screenshots_must_be_real_pngs():
    review = _workflow("designer-agent.yml")["jobs"]["design-review"]
    check = next(s for s in review["steps"] if s.get("name", "").startswith("Check"))
    assert "89504e470d0a1a0a" in check["run"]
    assert "10485760" in check["run"]
