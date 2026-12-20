"""Owner feedback fixes on the live map: country zoom across 180°, legend that
minimizes, one dropdown per filter (Country, Hazard, Severity), lighter water.
No browser and no network; the box maths runs in Node when it is installed."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
HTML = (SITE / "index.html").read_text(encoding="utf-8")
JS = (SITE / "app.js").read_text(encoding="utf-8")
CSS = (SITE / "style.css").read_text(encoding="utf-8")
TOKENS = (SITE / "tokens.css").read_text(encoding="utf-8")
SPEC = (ROOT / "docs/design/capf-map.md").read_text(encoding="utf-8")
SYSTEM = (ROOT / "docs/design/system.md").read_text(encoding="utf-8")


def js_function(name):
    start = JS.index(f"  function {name}(")
    end = JS.index("\n  }\n", start) + len("\n  }\n")
    return JS[start:end]


def run_boxes(script):
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    code = js_function("bbox") + js_function("unionBox") + script
    out = subprocess.run(
        ["node", "-e", code], capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout)


# AGPT-75: countries across the 180° line ---------------------------------------


def test_bbox_wraps_across_180_for_a_shape_like_russia():
    # Mainland from 20°E to 180°, Chukotka from -180° to -170°.
    box = run_boxes(
        "console.log(JSON.stringify(bbox({coordinates: ["
        "[[[20,50],[180,50],[180,70],[20,70],[20,50]]],"
        "[[[-180,64],[-170,64],[-170,70],[-180,70],[-180,64]]]]})));"
    )
    assert box == [20, 50, 190, 70]


def test_bbox_wraps_for_a_shape_like_the_usa_with_the_aleutians():
    box = run_boxes(
        "console.log(JSON.stringify(bbox({coordinates: ["
        "[[[-125,25],[-67,25],[-67,49],[-125,49],[-125,25]]],"
        "[[[172,51],[179,51],[179,53],[172,53],[172,51]]]]})));"
    )
    assert box[0] == 172 and box[2] == 293
    assert box[2] - box[0] < 180


def test_bbox_unchanged_for_a_country_that_does_not_cross_180():
    box = run_boxes(
        "console.log(JSON.stringify(bbox({coordinates: "
        "[[[7,37],[18,37],[18,47],[7,47],[7,37]]]})));"
    )
    assert box == [7, 37, 18, 47]


def test_union_of_boxes_wraps_when_narrower_and_keeps_normal_boxes():
    wrapped = run_boxes(
        "console.log(JSON.stringify(unionBox([[170,-20,179,-15],[-179,-20,-175,-15]])));"
    )
    assert wrapped == [170, -20, 185, -15]
    plain = run_boxes(
        "console.log(JSON.stringify(unionBox([[-10,35,5,45],[10,40,20,50]])));"
    )
    assert plain == [-10, 35, 20, 50]


def test_fitting_uses_the_wrapping_boxes():
    assert "unionBox(boxes)" in js_function("placeBounds")
    assert "unionBox(" in js_function("fitTo")
    assert "boxInView(" in JS


# AGPT-76: the legend minimizes, never disappears --------------------------------


def test_legend_head_is_a_minimize_toggle_and_no_close_button():
    assert 'id="legend-close"' not in HTML
    assert re.search(
        r'<button class="legend-toggle"[^>]*id="legend-toggle"[^>]*'
        r'aria-expanded="true"[^>]*aria-controls="legend-body"',
        HTML,
    )
    assert 'id="legend-body"' in HTML
    # The map-controls layers button is gone: one obvious way to the legend.
    controls = HTML[HTML.index('<div class="map-controls">') : HTML.index("</section>")]
    assert controls.count('id="legend-toggle"') == 1


def test_legend_state_is_remembered_and_starts_minimized_on_phone():
    body = js_function("setLegend") + js_function("initialLegend")
    assert "sessionStorage" in body
    assert '"is-min"' in body
    assert "max-width: 767px" in body
    assert ".legend.is-min" in CSS


# AGPT-77: one dropdown per filter, order Country, Hazard, Severity --------------


def test_filter_bar_order_is_country_hazard_severity():
    order = re.findall(r'class="filter-btn"[^>]*data-filter="(\w+)"', HTML)
    assert order == ["country", "event", "severity"]
    groups = re.findall(r'data-group="(\w+)"', HTML)
    assert groups == ["country", "event", "severity"]


def test_each_filter_opens_only_its_own_section_on_desktop():
    body = js_function("openFilter")
    assert "panel.dataset.only = key" in body
    assert "--pop-left" in body
    for key in ("country", "event", "severity"):
        assert (
            f'.panel-left[data-only="{key}"] .filter-group:not([data-group="{key}"])'
            in CSS
        )
    assert "--filter-pop-width" in TOKENS and "--filter-pop-width" in CSS


def test_clear_in_a_dropdown_clears_only_that_filter_and_phone_keeps_one_sheet():
    assert "clearFilter(only)" in JS
    assert 'data-filter="all"' in HTML


def test_spec_describes_the_split_filters_and_the_minimized_legend():
    assert "Order everywhere: Country, Hazard, Severity" in SPEC
    assert "minimizes it to that head bar" in SPEC


# AGPT-78: lighter water ---------------------------------------------------------


def test_water_colour_is_a_token_applied_to_the_basemap():
    assert re.search(r"--map-water:\s*#262a31", TOKENS)
    assert "--map-water" in SYSTEM
    assert 'token("--map-water")' in js_function("waterColour")
    assert "waterColour();" in JS


def test_one_click_on_a_country_at_world_zoom_lists_all_its_alerts():
    body = js_function("countryPlace")
    assert "function countryPlace(cc, all)" in body
    assert "all ||" in body
    assert "selectPlace(countryPlace(f.properties.cc, true))" in JS
    assert "countryPlace(keep.key, keep.all)" in JS
    assert "one click on it opens the whole" in SPEC
