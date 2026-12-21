"""QA checks for AGPT-99: no claim that all data is official; new trust line."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
INDEX = (SITE / "index.html").read_text(encoding="utf-8")
ABOUT = (SITE / "about.html").read_text(encoding="utf-8")
APP = (SITE / "app.js").read_text(encoding="utf-8")
ABOUT_JS = (SITE / "about.js").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")

LINE = (
    "Zarzari combines official warnings with automatic and model-based signals. "
    "Every item shows its source. Always check the official source before acting."
)
OLD_CLAIMS = [
    "Official alerts worldwide",
    "official alerts worldwide",
    "Loading official alerts",
    "No official alert from the last 24 hours",
    "shows official alerts from national authorities",
    "official feeds",
]


def test_ac1_no_old_claims_in_pages_or_scripts():
    for name, text in [
        ("index.html", INDEX),
        ("about.html", ABOUT),
        ("app.js", APP),
        ("about.js", ABOUT_JS),
    ]:
        for old in OLD_CLAIMS:
            assert old not in text, (name, old)


def test_ac1_title_and_meta_tags_are_new():
    assert "<title>Zarzari: hazards and people, worldwide</title>" in INDEX
    assert (
        'property="og:title" content="Zarzari: hazards and people, worldwide"'
        in INDEX
    )
    assert f'name="description" content="{LINE}"' in INDEX
    assert f'property="og:description" content="{LINE}"' in INDEX
    assert "Warnings and hazard signals · with their sources" in INDEX
    for tag in re.findall(r"<meta[^>]+>|<title>.*?</title>", INDEX + ABOUT):
        assert "official alerts" not in tag.lower(), tag


def test_ac2_line_on_map_page_desktop_phone_and_panel():
    for cls in ("trust-phone", "trust-line", "panel-trust"):
        m = re.search(r'class="%s">(.*?)(?:<a |</p>)' % cls, INDEX, re.S)
        assert m, cls
        assert m.group(1).strip() == LINE, cls


def test_ac2_line_on_about_page():
    assert f'<p class="lead">{LINE}</p>' in ABOUT


def test_ac3_per_alert_official_wording_kept():
    assert "Official alert (original message)" in APP
    assert '"Official alerts: "' in APP
    assert "Official alerts for " in APP
    assert "For official alerts, follow your national authority" in INDEX


def test_ac4_readme_opening():
    opening = " ".join(README.split("\n\n")[1].split())
    assert "combines official warnings" in opening
    assert "automatic and model-based signals" in opening
    assert LINE in " ".join(README.replace(">", " ").replace("*", "").split())
    assert "Official alerts worldwide" not in README


def test_loading_and_empty_state_texts_neutral():
    assert "Loading alerts…" in INDEX
    assert "Loading alerts…" in APP
    assert "No alert from the last 24 hours is in force" in APP


def test_about_feeds_intro_neutral():
    assert "CAP feeds were read" in ABOUT_JS


def test_about_says_signals_are_not_official():
    assert "are not official warnings" in " ".join(ABOUT.split())
