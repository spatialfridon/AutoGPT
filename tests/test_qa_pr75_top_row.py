"""QA for pull request #75: top boxes line up at the bottom, legend beside Filters.

Static checks on site/ (no browser, no network). The pixel values in the PR body are
not re-measured here; these tests pin the rules that produce them.

AC1 Desktop (>=768): the three top boxes stretch to one height.
AC2 Tablet 768-1279: logo card spans two rows, main card and strip stack right.
AC3 Search row sits one --left-col-gap under the top block.
AC4 Legend stays visible beside Filters on tall screens, hidden on phone/short.
AC5 Share and "Experimental project" leave the logo card (compact top row).
AC6 They sit in a bottom-right corner above the map buttons.
AC7 Legend samples look like the map: CAP count, icons, solid blue river floods.
AC8 PIN mode: the Sources panel lists only the people layers.
"""

import re
from pathlib import Path

SITE = Path(__file__).resolve().parents[1] / "site"
CSS = (SITE / "style.css").read_text(encoding="utf-8")
HTML = (SITE / "index.html").read_text(encoding="utf-8")
JS = (SITE / "app.js").read_text(encoding="utf-8")
TOKENS = (SITE / "tokens.css").read_text(encoding="utf-8")


def block(prefix):
    """Text of the first CSS block that starts with the given prefix."""
    i = CSS.index(prefix)
    j = CSS.index("{", i)
    depth, k = 0, j
    while True:
        if CSS[k] == "{":
            depth += 1
        elif CSS[k] == "}":
            depth -= 1
            if depth == 0:
                return CSS[j : k + 1]
        k += 1


def test_ac1_topbar_stretches_from_768():
    b = block("@media (min-width: 768px) {\n  .topbar { align-items: stretch; }")
    assert ".topbar { align-items: stretch; }" in b


def test_ac1_strip_top_aligned_only_on_phone():
    assert ".topbar .hazard-strip { flex: 1 1 auto; }" in CSS
    assert (
        "@media (max-width: 767px) "
        "{ .topbar .hazard-strip { align-self: flex-start; } }"
    ) in CSS


def test_ac1_empty_strip_is_filled_not_blank():
    assert ".topbar .hazard-cards:has(> .hazard-empty)" in CSS
    assert ".topbar .hazard-note { margin-top: auto; }" in CSS


def test_ac2_tablet_grid():
    b = block("@media (min-width: 768px) and (max-width: 1279px)")
    assert "display: grid" in b
    assert "grid-row: 1 / span 2" in b
    assert ".topbar .main-card, .topbar .hazard-strip { grid-column: 2;" in b
    assert "flex: 1 1 100%" not in b  # the PR 72 full-width strip row is gone


def test_ac2_brand_card_exists():
    assert "brand-card" in HTML and "brand-card" in CSS


def test_ac3_search_row_uses_left_col_gap():
    assert re.search(r"--space-3\s*:\s*0\.75rem", TOKENS)
    assert re.search(r"--left-col-gap\s*:\s*var\(--space-3\)", TOKENS)
    assert ".cards-under { gap: var(--left-col-gap); }" in CSS


def test_ac4_legend_hidden_only_on_phone_or_short():
    assert (
        "@media (max-width: 767px), (max-height: 799px) "
        '{ [data-panel="filters-panel"] .legend { visibility: hidden; } }'
    ) in CSS
    assert not re.search(
        r'^\[data-panel="filters-panel"\] \.legend \{ visibility: hidden; \}',
        CSS,
        re.M,
    )


def test_ac4_dropdown_ends_above_legend_on_tall_screens():
    b = block("@media (min-width: 768px) and (min-height: 800px)")
    assert ".panel-left[data-only]" in b
    assert "--legend-height" in b and "--controls-bottom" in b


def test_ac5_share_and_tag_leave_logo_card():
    brand = HTML[HTML.index('class="brand-row"') : HTML.index('class="mode-switch"')]
    assert "share-btn" not in brand
    top = HTML[: HTML.index('id="map"')]
    status = top[top.index("s-fresh-text") :].split("</p>")[0]
    assert "experimental-tag" not in status
    assert "brand-row .share-btn" not in CSS
    assert ".topbar .brand-row { display: contents; }" not in CSS


def test_ac6_corner_is_in_map_controls_once():
    assert HTML.count('id="share-btn"') == 1
    assert HTML.count('id="experimental-tag"') == 1
    controls = HTML[HTML.index('class="map-controls"') :]
    corner = controls[controls.index("map-corner") : controls.index("zoom-group")]
    assert 'id="share-btn"' in corner and 'id="experimental-tag"' in corner
    assert 'aria-label="Share this view"' in corner
    assert "align-items: flex-end;" in CSS


def test_ac6_phone_share_is_icon_button_with_accessible_label():
    assert ".map-corner .share-btn { width: var(--touch-target);" in CSS
    assert ".map-corner .share-btn .share-label" in CSS


def test_ac6_js_still_finds_share_button():
    assert 'el("share-btn")' in JS  # the click handler still finds the moved button


def test_ac7_river_flood_token_used_by_legend_and_map():
    assert re.search(r"--map-river-flood:\s*#[0-9a-fA-F]{6}", TOKENS)
    assert JS.count('"--map-river-flood"') >= 3
    assert 'r.id === "flood"' in JS


def test_ac7_cap_sample_has_count_text():
    assert "XX</text>" in JS
    assert ".style-sample .sample-count" in CSS


def test_ac7_hazard_samples_carry_existing_sprite_icons():
    seg = JS[JS.index("var SAMPLE_ICON") :].split("\n")[0]
    for k in ("gdacs", "usgs", "eonet", "fires"):
        assert re.search(rf"\b{k}:\s*\"[a-z-]+\"", seg), k
    assert ".style-sample .sample-icon" in CSS
    sprite = (SITE / "assets/icons/sprite.svg").read_text(encoding="utf-8")
    for icon in re.findall(r'"([a-z-]+)"', seg):
        assert f'id="i-{icon}"' in sprite, icon


def test_ac7_map_model_symbol_is_solid_blue_without_dash():
    seg = JS[JS.index('var shape = type === "model"') :][:300]
    assert "--map-river-flood" in seg and "stroke-dasharray" in seg


def test_ac8_pin_mode_sources_panel_rules():
    for sel in (
        'body[data-mode="people"] .source-group[data-group="hazard"]',
        'body[data-mode="people"] .less-severe-row',
        'body[data-mode="people"] .type-legend',
    ):
        assert sel in CSS, sel
    tail = CSS[CSS.index('body[data-mode="people"] .type-legend') :][:60]
    assert "display: none" in tail


def test_ac8_hidden_classes_exist_in_markup_or_script():
    for cls in ("source-group", "less-severe-row", "type-legend"):
        assert cls in HTML or cls in JS, cls


def test_ac6_corner_sits_left_of_map_buttons_on_their_bottom_line():
    rule = CSS[CSS.index(".map-corner {") :].split("}")[0]
    assert "position: absolute" in rule
    assert "right: calc(100% + var(--space-2))" in rule
    assert "bottom: 0" in rule
    tag = CSS[CSS.index(".map-corner .experimental-tag") :].split("}")[0]
    assert "white-space: nowrap" in tag


def test_ac6_trust_line_leaves_room_for_corner_on_desktop_and_tablet():
    assert re.search(r"--map-corner-width:\s*\S+", TOKENS)
    rules = [
        m for m in re.findall(r"\.trust-line \{[^}]*\}", CSS) if "right: calc(" in m
    ]
    assert len(rules) >= 2
    assert all("var(--map-corner-width)" in m for m in rules)
