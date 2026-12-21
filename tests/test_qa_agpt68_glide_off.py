"""QA tests for the PR "Switch GLIDE off until ADRC replies" (AGPT-68 follow-up)."""

from pathlib import Path

import yaml

from cap_alerts import glide

ROOT = Path(__file__).parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "people-data.yml"


def steps():
    doc = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    return next(iter(doc["jobs"].values()))["steps"]


def glide_step():
    found = [s for s in steps() if "cap_alerts.glide" in s.get("run", "")]
    assert len(found) == 1
    return found[0]


def test_glide_step_runs_only_when_variable_is_true():
    cond = str(glide_step().get("if", ""))
    assert "vars.GLIDE_ENABLED" in cond
    assert "'true'" in cond


def test_glide_step_failure_still_tolerated_when_on():
    assert glide_step().get("continue-on-error") is True


def test_other_steps_are_not_gated_by_glide_variable():
    for s in steps():
        if "cap_alerts.glide" not in s.get("run", ""):
            assert "GLIDE_ENABLED" not in str(s.get("if", ""))


def test_variable_is_not_set_by_the_workflow():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "GLIDE_ENABLED: " not in text and "GLIDE_ENABLED=true" not in text


def test_status_says_no_glide_data_when_file_missing(tmp_path):
    block = glide.status_block(tmp_path / "people" / "glide.json")
    assert block["ok"] is False
    assert block["error"] == "no GLIDE data in this build"


def test_glide_code_still_present():
    assert callable(glide.main) and callable(glide.parse)


def test_docs_say_switched_off_and_how_to_enable():
    deploy = (ROOT / "docs/ops/DEPLOYMENT.md").read_text(encoding="utf-8")
    assert "GLIDE_ENABLED" in deploy and "**Off**" in deploy
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Off until ADRC replies" in readme
    sources = (ROOT / "docs/research/data-sources.md").read_text(encoding="utf-8")
    assert "switched off until ADRC replies" in sources
