"""QA for AGPT-51: sources panel, one map layer per source, type looks."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "site/app.js").read_text(encoding="utf-8")
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")
TOKENS = (ROOT / "site/tokens.css").read_text(encoding="utf-8")

ROWS = {
    "hazard": [
        "CAP alerts",
        "GDACS",
        "Earthquakes (USGS)",
        "Storms and volcanoes (NASA EONET)",
        "River floods (Open-Meteo)",
        "Fires",
        "Forecast signals",
    ],
    "people": [
        "People in need (HDX HAPI)",
        "Food insecurity (IPC Phase 3+)",
        "Displaced (IDMC, 180 days)",
    ],
}


def _rows_block() -> str:
    return APP.split("var SOURCE_ROWS = [", 1)[1].split("];", 1)[0]


def _fn(start: str, end: str) -> str:
    return APP.split(start, 1)[1].split(end, 1)[0]


# ---- AC1: ten sources, two groups, name, type label, last update ------------


def test_ac1_ten_rows_in_two_groups():
    block = _rows_block().replace("\n", " ")
    assert len(re.findall(r'group: "(?:hazard|people)"', block)) == 10
    for group, names in ROWS.items():
        for name in names:
            pattern = r'group: "%s"[^}]*?name: "%s"' % (group, re.escape(name))
            assert re.search(pattern, block), name


def test_ac1_panel_markup_and_group_headings():
    assert 'id="sources-panel"' in HTML and 'id="sources-groups"' in HTML
    assert "Hazards" in APP and "People" in APP


def test_ac1_type_label_and_update_come_from_situation_json():
    assert "s.type" in APP and "s.data_date" in APP and "s.available" in APP


def test_ac1_unavailable_rows_greyed_disabled_with_text():
    assert "Not available yet" in APP
    assert "is-unavailable" in APP and "is-unavailable" in CSS
    assert "disabled" in APP


def test_ac1_source_ids_exist_in_situation_py():
    from cap_alerts import situation

    ids = {s["id"] for s in situation.HAZARD_SOURCES + situation.PEOPLE_SOURCES}
    for sid in re.findall(r'sid: "(\w+)"', _rows_block()):
        assert sid in ids, sid


# ---- AC2: first visit, all available ticked --------------------------------


def test_ac2_first_visit_ticks_available_sources():
    body = _fn("function initialTicks()", "function saveTicks")
    assert ": true" in body
    assert "available && on" in body


def test_ac2_corrupt_saved_state_does_not_break():
    body = _fn("function initialTicks()", "function saveTicks")
    assert "try" in body and "catch" in body


def test_ac2_unavailable_cannot_be_ticked():
    body = _fn("function setSource(", "function tickAll")
    assert "!info.available" in body and "return" in body


# ---- AC3: untick hides at once ---------------------------------------------


def test_ac3_toggle_applies_layer_visibility_immediately():
    assert "applySourceLayers()" in _fn("function setSource(", "function tickAll")
    layers = _fn("function applySourceLayers()", "// Symbol images")
    assert "isTicked(" in layers and '"visibility"' in APP
    for part in ("src-", "-symbol", "-line", "people-", "CAP_LAYERS"):
        assert part in layers


def test_ac3_every_signal_source_has_own_layers():
    assert 'var SIGNAL_SOURCES = ["gdacs", "usgs", "eonet", "flood"]' in APP
    assert '"src-" + id + "-line"' in APP and '"src-" + id + "-symbol"' in APP
    assert '"people-" + g' in APP


def test_ac3_one_state_object_exposed_for_later_parts():
    for fn in ("isTicked", "setSource", "tickAll"):
        assert re.search(r"\b%s\b\s*:" % fn, APP), fn
    assert "state.sources" in APP


def test_ac3_data_files_read():
    for f in ("gdacs.geojson", "earthquakes.json", "eonet.json", "flood_signals.json"):
        assert f in APP, f


# ---- AC4: official / automatic / model differ by more than colour ----------


def test_ac4_three_distinct_dashes_and_shapes():
    dashes = {
        k: re.search(r"--map-dash-%s:\s*([^;]+);" % k, TOKENS).group(1).strip()
        for k in ("official", "automatic", "model")
    }
    assert len(set(dashes.values())) == 3
    assert 'official: "circle", automatic: "diamond", model: "square"' in APP


def test_ac4_type_labels_shown():
    for label in ("Official", "Automatic", "Model"):
        assert label in HTML or label in APP
    assert ".type-tag.type-automatic" in CSS and ".type-tag.type-model" in CSS


def test_ac4_line_dash_set_per_source_type():
    assert '"line-dasharray"' in APP and "dashOf(type)" in APP


def test_ac4_colour_carries_only_severity():
    body = _fn("function symbolSvg(", "function svgImage")
    assert '"--sev-" + sev' in body


# ---- AC5: people soft fill below hazard outlines and symbols ---------------


def test_ac5_people_layers_below_cap_and_hazards():
    body = _fn("function addSourceLayers()", "function drawSources")
    people, hazards = body.split("SIGNAL_SOURCES.forEach", 1)
    assert "}, underAlerts)" in people and 'type: "fill"' in people
    assert "}, labels)" in hazards
    assert 'type: "symbol"' in hazards and "underAlerts" not in hazards


def test_ac5_people_fill_is_soft():
    m = re.search(r"--map-people-fill-opacity:\s*([\d.]+)", TOKENS)
    assert m and 0 < float(m.group(1)) <= 0.6


def test_ac5_zero_or_missing_people_figure_not_filled():
    assert 'typeof v === "number" && v > 0' in APP


# ---- AC6: phone sheet, dark theme, syntax ----------------------------------


def test_ac6_phone_bottom_sheet():
    mobile = CSS.split("@media (max-width: 767px)")[-1]
    assert ".sources-panel" in mobile and "width: 100%" in mobile
    assert 'id="sources-phone"' in HTML


def test_ac6_panel_css_uses_tokens_not_colour_literals():
    start = CSS.index(".sources-panel {")
    block = CSS[start : start + 3000]
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(", block)
    assert "color-scheme: dark" in TOKENS


def test_ac6_tokens_defined():
    for t in ("--map-dash-official", "--map-symbol-size", "--map-people-fill-opacity"):
        assert t in TOKENS


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_ac6_app_js_parses():
    r = subprocess.run(
        ["node", "--check", str(ROOT / "site/app.js")], capture_output=True, text=True
    )
    assert r.returncode == 0, r.stderr


def test_items_link_back_to_source():
    assert "Open the event at" in APP and "Open the forecast at" in APP
