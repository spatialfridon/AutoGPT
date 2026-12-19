"""QA tests for AGPT-3 (DevOps agent). They check repository files only."""
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[4]
WORKFLOWS = ROOT / ".github" / "workflows"
GATES = ["tests.yml", "dev-agent.yml", "review-agent.yml", "qa-agent.yml"]


def _workflow(name: str) -> dict:
    return yaml.safe_load((WORKFLOWS / name).read_text())


def _triggers(wf: dict) -> dict:
    # PyYAML parses the bare key `on` as boolean True.
    return wf.get("on", wf.get(True))


# Criterion 1
def test_devops_workflow_exists_and_uses_jira_dispatch():
    wf = _workflow("devops-agent.yml")
    assert "jira-ready" in _triggers(wf)["repository_dispatch"]["types"]
    dev = _triggers(_workflow("dev-agent.yml"))
    assert dev["repository_dispatch"]["types"] == ["jira-ready"]


def test_devops_workflow_runs_only_for_devops_label():
    jobs = _workflow("devops-agent.yml")["jobs"]
    assert jobs
    for job in jobs.values():
        cond = job.get("if", "")
        assert "labels" in cond and "'devops'" in cond
        assert "!" not in cond


def test_devops_workflow_has_no_other_trigger():
    assert set(_triggers(_workflow("devops-agent.yml"))) == {"repository_dispatch"}


# Criterion 2
def test_dev_agent_skips_devops_and_qa_check():
    cond = _workflow("dev-agent.yml")["jobs"]["implement"]["if"]
    assert "!contains(github.event.client_payload.labels, 'devops')" in cond
    assert "!contains(github.event.client_payload.labels, 'qa-check')" in cond


def test_dev_agent_skip_list_is_limited_to_ticket_scope():
    cond = _workflow("dev-agent.yml")["jobs"]["implement"]["if"]
    assert "'setup'" not in cond


def test_no_qa_ticket_workflow_added():
    assert not (WORKFLOWS / "qa-ticket.yml").exists()


# Criterion 3
@pytest.mark.parametrize(
    "path", [".claude/agents/devops.md", ".claude/skills/devops/SKILL.md"]
)
def test_role_files_define_allowed_and_forbidden_paths(path):
    text = (ROOT / path).read_text()
    assert text.startswith("---\nname: devops")
    for allowed in (".github/workflows/", "scripts/", "ops/", "docs/ops/"):
        assert allowed in text
    assert "autogpts/autogpt/autogpt/" in text
    assert "autogpts/autogpt/tests/" in text
    assert "Never" in text or "Not allowed" in text


def test_role_files_exclude_gate_workflows():
    agent = (ROOT / ".claude/agents/devops.md").read_text()
    skill = (ROOT / ".claude/skills/devops/SKILL.md").read_text()
    for gate in GATES:
        assert gate in agent
        assert gate in skill


def test_devops_workflow_points_to_role_files():
    wf = (WORKFLOWS / "devops-agent.yml").read_text()
    assert ".claude/agents/devops.md" in wf
    assert ".claude/skills/devops/SKILL.md" in wf


# Criterion 6
def test_reviewer_checks_devops_paths_as_blocking():
    text = (ROOT / ".claude/agents/reviewer.md").read_text()
    line = next(x for x in text.splitlines() if "label `devops`" in x)
    assert ".claude/skills/devops/SKILL.md" in line
    assert "blocking" in line


# Edge cases: no secrets, files parse
@pytest.mark.parametrize("name", ["devops-agent.yml", "dev-agent.yml"])
def test_workflows_are_valid_yaml_without_literal_secrets(name):
    text = (WORKFLOWS / name).read_text()
    assert yaml.safe_load(text)["jobs"]
    assert "sk-ant-" not in text
    assert "sk-proj-" not in text
