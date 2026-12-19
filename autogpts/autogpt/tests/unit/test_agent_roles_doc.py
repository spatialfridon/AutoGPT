"""QA tests for AGPT-8: docs/agents/ROLES.md and the files that refer to it."""
import re
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[4]
ROLES = REPO_ROOT / "docs" / "agents" / "ROLES.md"
CLAUDE_MD = REPO_ROOT / "CLAUDE.md"
REVIEWER_MD = REPO_ROOT / ".claude" / "agents" / "reviewer.md"
DOR_SKILL = REPO_ROOT / ".claude" / "skills" / "definition-of-ready" / "SKILL.md"

ROLE_HEADINGS = [
    "Developer agent",
    "Reviewer agent",
    "QA agent",
    "DevOps agent",
    "Scrum routine",
    "Sprint planner",
]
ROLE_PARTS = ["May", "May not", "Files it may change", "Labels it sets"]


def _sections(text: str) -> dict:
    parts = re.split(r"^## (.+)$", text, flags=re.MULTILINE)
    return {parts[i].strip(): parts[i + 1] for i in range(1, len(parts) - 1, 2)}


@pytest.fixture(scope="module")
def roles_text() -> str:
    assert ROLES.is_file(), "docs/agents/ROLES.md is missing"
    return ROLES.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def sections(roles_text) -> dict:
    return _sections(roles_text)


# AC 1 ------------------------------------------------------------------------
@pytest.mark.parametrize("heading", ROLE_HEADINGS)
def test_ac1_role_section_exists(sections, heading):
    assert heading in sections


@pytest.mark.parametrize("heading", ROLE_HEADINGS)
@pytest.mark.parametrize("part", ROLE_PARTS)
def test_ac1_role_section_has_part(sections, heading, part):
    assert f"**{part}**" in sections[heading]


@pytest.mark.parametrize("heading", ROLE_HEADINGS)
def test_ac1_no_placeholders(sections, heading):
    body = sections[heading].lower()
    assert "not defined yet" not in body
    assert "not agreed yet" not in body


def test_ac1_qa_labels_match_instruction_file(sections):
    qa = REPO_ROOT / ".claude" / "agents" / "qa.md"
    assert "needs-fix" in qa.read_text(encoding="utf-8")
    assert "needs-fix" in sections["QA agent"]


def test_ac1_reviewer_labels_match_instruction_file(sections):
    text = REVIEWER_MD.read_text(encoding="utf-8")
    for label in ("review-passed", "needs-fix"):
        assert label in text
        assert label in sections["Reviewer agent"]


# AC 2 ------------------------------------------------------------------------
def test_ac2_definition_of_ready_present(sections):
    assert "Definition of Ready" in sections
    assert re.search(r"^1\. ", sections["Definition of Ready"], re.MULTILINE)


def test_ac2_definition_of_done_present_and_agreed(sections):
    dod = sections["Definition of Done"]
    assert re.search(r"^1\. ", dod, re.MULTILINE)
    assert "not agreed" not in dod.lower()


def test_ac2_dor_matches_skill_file(sections):
    skill = DOR_SKILL.read_text(encoding="utf-8").lower()
    assert "refined" in skill
    assert "refined" in sections["Definition of Ready"]


# AC 3 ------------------------------------------------------------------------
def test_ac3_claude_md_links_to_roles():
    text = CLAUDE_MD.read_text(encoding="utf-8")
    match = re.search(r"\]\((docs/agents/ROLES\.md)\)", text)
    assert match, "CLAUDE.md does not link to docs/agents/ROLES.md"
    assert (REPO_ROOT / match.group(1)).is_file()


# AC 4 ------------------------------------------------------------------------
def test_ac4_reviewer_refers_to_roles():
    assert "docs/agents/ROLES.md" in REVIEWER_MD.read_text(encoding="utf-8")


def test_ac4_reviewer_checklist_numbering_is_continuous():
    lines = REVIEWER_MD.read_text(encoding="utf-8").splitlines()
    numbers = [int(m.group(1)) for line in lines if (m := re.match(r"(\d+)\. ", line))]
    assert numbers == list(range(1, len(numbers) + 1))


# AC 5 ------------------------------------------------------------------------
def _current_branch():
    """Branch under test: the PR head in GitHub Actions, else the local branch."""
    import os

    branch = os.environ.get("GITHUB_HEAD_REF", "")
    if branch:
        return branch
    r = subprocess.run(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    return r.stdout.strip() if r.returncode == 0 else ""


def test_ac5_only_docs_and_agent_files_changed():
    # AC 5 is a scope rule for the AGPT-8 pull request only. Later pull requests
    # (developer, DevOps, pipeline) change other files on purpose.
    if not _current_branch().startswith("AGPT-8"):
        pytest.skip("scope check applies only to the AGPT-8 branch")
    base = None
    for ref in ("origin/develop", "develop"):
        r = subprocess.run(
            ["git", "merge-base", ref, "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        if r.returncode == 0:
            base = r.stdout.strip()
            break
    if base is None:
        pytest.skip("develop is not available to diff against")
    diff = subprocess.run(
        ["git", "diff", "--name-only", f"{base}..HEAD"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    allowed = ("docs/", ".claude/", "CLAUDE.md", "autogpts/autogpt/tests/unit/test_")
    bad = [f for f in diff if not f.startswith(allowed)]
    assert not bad, f"non-documentation files changed: {bad}"
    assert not any(f.startswith("autogpts/autogpt/autogpt/") for f in diff)


# Edge cases ------------------------------------------------------------------
def test_edge_no_secrets_in_roles(roles_text):
    assert not re.search(r"sk-[A-Za-z0-9]{20,}", roles_text)


def test_edge_relative_links_resolve(roles_text):
    for target in re.findall(r"\]\(([^)#]+)\)", roles_text):
        if "://" in target:
            continue
        assert (ROLES.parent / target).exists(), target
