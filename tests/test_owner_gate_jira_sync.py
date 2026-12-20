"""Checks the owner-approval and jira-sync workflows."""

import re
from pathlib import Path

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"

pytestmark = pytest.mark.skipif(not WORKFLOWS.is_dir(), reason=".github not available")


def load(name):
    data = yaml.safe_load((WORKFLOWS / f"{name}.yml").read_text())
    # YAML 1.1 reads the key `on` as True
    if True in data:
        data["on"] = data.pop(True)
    return data


def text(name):
    return (WORKFLOWS / f"{name}.yml").read_text()


# owner-approval


def test_owner_approval_uses_pull_request_target_on_develop():
    on = load("owner-approval")["on"]
    assert list(on) == ["pull_request_target"]
    assert on["pull_request_target"]["branches"] == ["develop"]


def test_owner_approval_triggers_on_label_and_push_events():
    types = load("owner-approval")["on"]["pull_request_target"]["types"]
    for t in ("opened", "synchronize", "reopened", "labeled", "unlabeled"):
        assert t in types


def test_owner_approval_never_checks_out_pr_code():
    assert "actions/checkout" not in text("owner-approval")


def test_owner_approval_job_name_matches_check_name():
    assert "owner-approval" in load("owner-approval")["jobs"]


def test_owner_approval_gates_pipeline_paths():
    t = text("owner-approval")
    for path in (r"\.github/", r"\.claude/", "docs/agents/", r"CLAUDE\.md"):
        assert path in t


def test_owner_approval_gates_owner_review_label_even_if_removed():
    t = text("owner-approval")
    assert "owner-review" in t
    assert '.event == "labeled"' in t  # looks at label history


def test_owner_approval_requires_owner_as_actor():
    t = text("owner-approval")
    assert "OWNER: spatialfridon" in t
    assert '"$who" != "$OWNER"' in t


def test_owner_approval_drops_label_on_push():
    first = load("owner-approval")["jobs"]["owner-approval"]["steps"][0]
    assert first["if"] == "github.event.action == 'synchronize'"
    assert "DELETE" in first["run"] and "owner-approved" in first["run"]


def test_owner_approval_fails_without_label():
    t = text("owner-approval")
    assert "exit 1" in t and "grep -qx owner-approved" in t


def test_owner_approval_passes_when_no_approval_needed():
    t = text("owner-approval")
    assert 'if [ -z "$need" ]' in t and "exit 0" in t


def test_owner_approval_does_not_use_untrusted_input_in_shell():
    t = text("owner-approval")
    assert "github.event.pull_request.title" not in t
    assert "github.head_ref" not in t


# jira-sync


def test_jira_sync_triggers():
    on = load("jira-sync")["on"]
    assert set(on) == {"workflow_run", "pull_request"}
    assert set(on["workflow_run"]["workflows"]) == {
        "review-agent",
        "designer-agent",
        "qa-agent",
        "dev-agent",
    }
    assert on["workflow_run"]["types"] == ["completed"]
    assert on["pull_request"]["types"] == ["closed"]
    assert on["pull_request"]["branches"] == ["develop"]


def test_jira_sync_workflow_names_exist():
    for name in load("jira-sync")["on"]["workflow_run"]["workflows"]:
        assert load(name)["name"] == name


def test_jira_sync_only_on_merged_prs():
    cond = load("jira-sync")["jobs"]["comment"]["if"]
    assert "github.event.pull_request.merged" in cond


def test_jira_sync_does_nothing_without_secrets():
    t = text("jira-sync")
    assert '[ -z "$URL" ] || [ -z "$SECRET" ]' in t
    assert "skipping" in t


def test_jira_sync_uses_webhook_secrets_only():
    t = text("jira-sync")
    assert "secrets.JIRA_WEBHOOK_URL" in t
    assert "secrets.JIRA_WEBHOOK_SECRET" in t
    for bad in ("JIRA_API_TOKEN", "JIRA_USER", "atlassian.net/rest"):
        assert bad not in t


def test_jira_sync_token_read_only():
    perms = load("jira-sync")["jobs"]["comment"]["permissions"]
    assert "write" not in perms.values()


def test_jira_sync_extracts_key_from_title_start():
    t = text("jira-sync")
    assert "grep -oE '^[A-Z][A-Z0-9]+-[0-9]+'" in t
    assert "No ticket key" in t


def test_jira_sync_covers_every_stage():
    t = text("jira-sync")
    for stage in ("*:review-agent", "*:qa-agent", "*:dev-agent", "pull_request:*"):
        assert stage in t


def test_jira_sync_merge_comment_has_summary_link_qa():
    t = text("jira-sync")
    assert "Work summary" in t and "What changed" in t
    assert "QA result" in t and "Pull request: $link" in t


def test_jira_sync_payload_built_with_jq():
    t = text("jira-sync")
    assert "jq -n --arg key" in t and "--arg text" in t


def test_jira_sync_key_regex_behaviour():
    rx = re.compile(r"^[A-Z][A-Z0-9]+-[0-9]+")
    assert rx.match("AGPT-6 As the product owner")
    assert not rx.match("Pipeline: owner approval gate")
    assert not rx.match("")
    assert not rx.match("fix AGPT-6")
