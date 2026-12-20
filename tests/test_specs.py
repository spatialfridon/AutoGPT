"""The epic plan in docs/specs: one rules file, five phase files, and one machine
check for every story."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPECS = ROOT / "docs/specs"


def stories(text):
    """Split a phase file into (heading, body) per '## n.m' story."""
    parts = re.split(r"^## (\d\.\d .+)$", text, flags=re.M)
    return list(zip(parts[1::2], parts[2::2]))


def test_rules_and_five_phase_files_exist():
    names = sorted(p.name for p in SPECS.glob("*.md"))
    phases = [f"phase-{n}.md" for n in range(1, 6)]
    # dashboard.md is the plan for the next sprint, not a phase file.
    assert names == ["00-rules.md", "dashboard.md"] + phases


def test_dashboard_plan_is_a_plan_with_machine_checks():
    text = (SPECS / "dashboard.md").read_text(encoding="utf-8")
    assert "plan only, nothing built" in text
    assert "## Machine checks" in text
    # Official warnings and automatic GDACS events are never added together.
    assert "never added together" in text


def test_every_story_has_a_machine_check():
    total = 0
    for n in range(1, 6):
        found = stories((SPECS / f"phase-{n}.md").read_text(encoding="utf-8"))
        assert found, f"phase-{n}.md has no stories"
        for heading, body in found:
            assert heading.startswith(f"{n}."), heading
            assert "**Machine check:**" in body, f"{heading} has no machine check"
            total += 1
    assert total == 26


def test_phase_1_stories_link_jira():
    text = (SPECS / "phase-1.md").read_text(encoding="utf-8")
    for key in range(44, 51):
        assert f"AGPT-{key}" in text


def test_no_email_address_in_specs():
    for page in SPECS.glob("*.md"):
        assert not re.search(
            r"[\w.+-]+@[\w-]+\.[\w.]+", page.read_text(encoding="utf-8")
        ), page.name
