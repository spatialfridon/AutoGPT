"""QA for PR 57: dashboard plan overlap section (docs only)."""

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "specs" / "next-sprint" / "dashboard.md"


def _section() -> str:
    text = DOC.read_text(encoding="utf-8")
    m = re.search(
        r"^### Repeat with the new hazard sources.*?(?=^## )", text, re.S | re.M
    )
    assert m, "new section missing"
    return m.group(0)


def _rows(sec):
    return [line for line in sec.splitlines() if line.startswith("|")]


def test_ac1_section_exists_after_overlap_section():
    text = DOC.read_text(encoding="utf-8")
    assert text.index("### The overlap is the finding") < text.index(
        "### Repeat with the new hazard sources"
    )


def test_ac1_per_source_rows():
    sec = _section()
    for name in ("GDACS", "USGS", "EONET", "Open-Meteo"):
        assert any(name in r for r in _rows(sec)), name


def test_ac1_total_and_last_night():
    sec = _section()
    assert "Last night" in sec
    total = [r for r in _rows(sec) if "Any hazard signal" in r]
    assert total and "55 of 1,184" in total[0] and "34" in total[0]


def test_ac1_arithmetic_is_consistent():
    sec = _section()
    assert "23 of the 55" in sec and 55 - 32 == 23
    assert "from 34 to 55" in sec and round(55 / 34, 1) == 1.6


def test_ac1_last_night_matches_earlier_section():
    text = DOC.read_text(encoding="utf-8")
    assert "34 regions with people" in text
    gdacs = [r for r in _rows(_section()) if r.startswith("| GDACS")][0]
    assert gdacs.rstrip(" |").endswith("34")


def test_ac2_labelled_point_in_time():
    sec = _section()
    assert "point-in-time snapshot" in sec.splitlines()[0]
    assert "2026-12-21" in sec.splitlines()[0]
    assert "point-in-time" in sec.split("\n", 1)[1]


def test_ac3_docs_only():
    base = subprocess.run(
        ["git", "merge-base", "origin/develop", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert base.returncode == 0
    out = subprocess.run(
        [
            "git",
            "diff",
            "--name-only",
            base.stdout.strip(),
            "HEAD",
            "--",
            "cap_alerts",
            "site",
            ".github",
            "run-tests.sh",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    ).stdout.split()
    assert out == []
