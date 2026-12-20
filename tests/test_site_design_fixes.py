"""Static checks for the AGPT-41 design-review fixes on PR #27 (no browser, no network)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
JS = (SITE / "app.js").read_text(encoding="utf-8")
CSS = (SITE / "style.css").read_text(encoding="utf-8")
TOKENS = (SITE / "tokens.css").read_text(encoding="utf-8")
ABOUT = (SITE / "about.html").read_text(encoding="utf-8")
SYSTEM = (ROOT / "docs/design/system.md").read_text(encoding="utf-8")

MAP_TOKENS = {
    "--map-stripe-width": "3",
    "--map-chip-radius": "12",
    "--map-chip-border": "1",
    "--map-chip-text-size": "12",
    "--map-line-country": "1",
}


def test_map_size_tokens_defined_read_and_documented():
    for name, value in MAP_TOKENS.items():
        assert re.search(re.escape(name) + r":\s*" + value + r"\b", TOKENS), name
        assert name in JS, f"{name} not read by app.js"
        assert name in SYSTEM, f"{name} not in docs/design/system.md"


def test_no_literal_map_sizes_in_app_js():
    assert not re.search(r'"line-width":\s*1\b', JS)
    assert not re.search(r'"text-size":\s*12\b', JS)
    assert not re.search(r"lineWidth\s*=\s*3\b", JS)


def test_long_place_title_is_shortened_and_clamped():
    assert "function shortTitle" in JS and "function topLevelParts" in JS
    assert '" and "' in JS and '" more"' in JS
    # Full name kept in the title attribute and shown once as a .where line.
    assert 'title="' in JS and "whereHtml" in JS
    block = re.search(r"\.place-title\s*\{[^}]*\}", CSS).group(0)
    assert "-webkit-line-clamp: 2" in block and "overflow: hidden" in block
    assert re.search(r"\.place-title-long\s*\{[^}]*--text-lg", CSS)


def test_filters_footer_wraps_so_button_is_not_cut_off():
    foot = re.search(r"\.panel-foot\s*\{[^}]*\}", CSS).group(0)
    assert "flex-wrap: wrap" in foot
    assert re.search(r"\.panel-foot \.btn\s*\{[^}]*flex:\s*1 1 auto", CSS)


def test_trust_line_hidden_under_detail_panel_on_desktop():
    assert re.search(
        r"\[data-panel=.detail-panel.\]\s*\.trust-line\s*\{\s*visibility:\s*hidden",
        CSS,
    )


def test_striped_country_gets_pin_chip():
    assert "count-chip-pin" in JS
    assert re.search(r'\["case",\s*\["get",\s*"loose"\],\s*"count-chip-pin"', JS)


def test_about_dashed_border_means_matched_by_zarzari():
    assert "A dashed border means Zarzari matched the region itself" in ABOUT
    assert "matched by name" not in ABOUT
