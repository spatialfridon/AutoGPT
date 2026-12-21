"""QA for AGPT-50: sources doc, README and DEPLOYMENT notes (docs only)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (ROOT / "docs/research/data-sources.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
DEPLOY = (ROOT / "docs/ops/DEPLOYMENT.md").read_text(encoding="utf-8")
PHASE1 = (ROOT / "docs/specs/phase-1.md").read_text(encoding="utf-8")


def summary_rows():
    block = SOURCES.split("## Summary")[1].split("\n## ")[0]
    return [r for r in block.splitlines() if r.startswith("| ") and "---" not in r]


def test_summary_header_has_terms_account_decision():
    header = summary_rows()[0]
    for col in ("Licence / terms", "Account", "Decision"):
        assert col in header


def test_every_summary_row_has_five_filled_cells():
    for row in summary_rows():
        cells = [c.strip() for c in row.strip("|").split(" | ")]
        assert len(cells) == 5, row
        assert all(cells), row


def test_every_phase_source_is_listed():
    names = [
        "Alert-Hub",
        "Natural Earth",
        "P-Codes",
        "HAPI",
        "MET Norway",
        "GDACS",
        "FEWS NET",
        "IDMC",
        "ReliefWeb",
        "GLIDE",
        "OpenAQ",
        "OpenFreeMap",
    ]
    for name in names:
        assert name in SOURCES, name


def test_new_sources_have_decisions():
    rows = summary_rows()
    for key, word in (("ReliefWeb API", "Not used"), ("[GLIDE]", "Use")):
        row = next(r for r in rows if key in r)
        assert f"**{word}" in row, row


def test_accounts_table_covers_new_sources():
    accounts = SOURCES.split("## Accounts")[1]
    for name in ("ReliefWeb", "GLIDE", "FEWS NET"):
        assert name in accounts


def test_attribution_table_present():
    assert "## Attribution lines shown on the site" in SOURCES
    assert "Displacement" in SOURCES and "Food security outlook" in SOURCES


def test_readme_background_data_section():
    section = README.split("## Background data")[1].split("\n## ")[0]
    for f in ("idmc.json", "glide.json", "gdacs.geojson", "summary.json"):
        assert f in section
    assert "data-sources.md" in section


def test_readme_limits_mention_people_idmc_gdacs():
    limits = README.split("## Limits")[1].split("\n## ")[0]
    assert "a year old" in limits
    assert "preliminary" in limits
    assert "GDACS" in limits and "not official" in limits


def test_deployment_weekly_people_data():
    section = DEPLOY.split("## Weekly people data")[1].split("\n## ")[0]
    for text in (
        "HAPI_APP_IDENTIFIER",
        "people-data",
        "Monday",
        "25 minutes",
        "5 failures",
        "delete",
    ):
        assert text in section, text
    assert "runs only from" not in section
    assert "default branch" in section


def test_deployment_claims_match_workflow():
    wf = (ROOT / ".github/workflows/people-data.yml").read_text(encoding="utf-8")
    assert "23 4 * * 1" in wf
    assert "HAPI_APP_IDENTIFIER" in wf
    assert "people-data" in wf


def test_about_page_has_no_new_attribution():
    pages = (ROOT / "site").rglob("*.html")
    text = "".join(p.read_text(encoding="utf-8") for p in pages)
    # AGPT-106 requires IDMC credited on the About page; GLIDE is switched off
    # and must stay off the site.
    assert "GLIDE" not in text


def test_phase1_match_value_is_outline():
    assert "authority_outline" not in PHASE1
    assert '"outline"' in PHASE1
    code = (ROOT / "cap_alerts/regions.py").read_text(encoding="utf-8")
    assert '"outline"' in code


def test_no_email_address_in_changed_docs():
    for text in (SOURCES, README, DEPLOY):
        assert not re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text)
