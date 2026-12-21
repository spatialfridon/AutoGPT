"""QA for PR #66: main people card, hazard cards, countries line.
Pure logic runs in Node (skipped if missing); markup and wiring are checked in text.
No network."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "site/index.html").read_text(encoding="utf-8")
JS = (ROOT / "site/app.js").read_text(encoding="utf-8")
CSS = (ROOT / "site/style.css").read_text(encoding="utf-8")


def fn(name):
    start = JS.index(f"  function {name}(")
    return JS[start : JS.index("\n  }\n", start) + 5]


def run(script, st):
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    code = (
        "var HAZARD_SOURCE_IDS=['cap','gdacs'];"
        f"var state={json.dumps(st)};"
        + fn("tickedHazardSources")
        + fn("cardCounts")
        + fn("roundFigure")
        + script
    )
    out = subprocess.run(
        ["node", "-e", code], capture_output=True, text=True, check=True
    )
    return json.loads(out.stdout)


def hz(source="cap", type_="flood", active=True, severe=True):
    return {"source": source, "type": type_, "active": active, "severe": severe}


def region(cc, need, hazards):
    return {
        "country_code": cc,
        "country": cc + "land",
        "people": {} if need is None else {"need": {"value": need}},
        "hazards": hazards,
    }


def state(regions, ticked=("cap", "gdacs")):
    return {
        "sourcesReady": True,
        "sourceInfo": {"cap": {"available": True}, "gdacs": {"available": True}},
        "sources": {s: True for s in ticked},
        "situation": {"regions": regions},
    }


def counts(regions, **kw):
    return run("console.log(JSON.stringify(cardCounts('need')));", state(regions, **kw))


# AC1: each region once, whole-region figure --------------------------------
def test_region_with_two_hazards_counted_once_in_total_but_in_each_type():
    c = counts({"r1": region("AA", 1000, [hz(type_="flood"), hz("gdacs", "storm")])})
    assert c["total"] == 1000
    assert c["byType"] == {"flood": 1000, "storm": 1000}
    assert c["groupTotal"] == 1000


def test_group_total_includes_regions_without_hazard():
    c = counts({"r1": region("AA", 1000, [hz()]), "r2": region("BB", 500, [])})
    assert c["total"] == 1000 and c["groupTotal"] == 1500
    assert c["countriesWithData"] == 2


def test_only_active_severe_and_ticked_sources_count():
    regs = {
        "r1": region("AA", 10, [hz(active=False)]),
        "r2": region("AA", 20, [hz(severe=False)]),
        "r3": region("AA", 40, [hz("gdacs")]),
        "r4": region("AA", 80, [hz("cap")]),
    }
    c = counts(regs, ticked=("cap",))
    assert c["total"] == 80 and c["regions"] == 1


# AC3: countries ----------------------------------------------------------------
def test_by_country_sums_per_country():
    regs = {
        "r1": region("AA", 100, [hz()]),
        "r2": region("AA", 50, [hz()]),
        "r3": region("BB", 70, [hz()]),
    }
    assert counts(regs)["byCountry"] == {"AA": 150, "BB": 70}


# AC4: no overlap, no data, nothing ticked ----------------------------------------
def test_no_overlap_gives_zero():
    c = counts({"r1": region("AA", 100, [])})
    assert c["total"] == 0 and c["countriesWithData"] == 1


def test_missing_figure_is_no_data_not_zero():
    c = counts({"r1": region("AA", None, [hz()])})
    assert c["countriesWithData"] == 0 and c["total"] == 0


def test_empty_situation_and_wrong_type_value():
    assert counts({})["countriesWithData"] == 0
    regs = {"r1": {"country_code": "AA", "people": {"need": {"value": "5"}}}}
    assert counts(regs)["groupTotal"] == 0


def test_nothing_ticked_counts_zero():
    assert counts({"r1": region("AA", 100, [hz()])}, ticked=())["total"] == 0


def test_no_overlap_and_no_data_texts_in_app():
    assert "No overlap with the selected sources right now" in JS
    assert "No hazard source is ticked" in JS
    assert "cannot count. This is not zero." in JS


# AC1 text -------------------------------------------------------------------------
def test_rounding_gives_about_and_million():
    r = run(
        "console.log(JSON.stringify([roundFigure(0),roundFigure(5),"
        "roundFigure(1234),roundFigure(2340000)]));",
        state({}),
    )
    assert r[0] == {"about": False, "text": "0"}
    assert r[1]["text"] == "fewer than 10"
    assert r[2] == {"about": True, "text": "1,200"}
    assert r[3] == {"about": True, "text": "2.3 million"}


def test_main_card_wording_and_groups():
    assert "based on " in JS and " hazard sources" in JS
    assert "live in a region with an active severe hazard" in JS
    for label in ("People in need", "IPC Phase 3+", "Displaced"):
        assert label in JS or label in HTML
    assert "group-switch" in HTML


# AC2: hazard cards ------------------------------------------------------------------
def test_hazard_cards_sorted_largest_first_and_note_present():
    assert "c.byType[b] - c.byType[a]" in JS
    assert "c.byType[t] > 0" in JS
    note = "A region can have more than one hazard, so these do not add up to the total."
    assert note in HTML
    order = JS.split("var HZ_ORDER")[1].split(";")[0]
    for t in ("flood", "storm", "fire", "earthquake", "heat", "cold", "other"):
        assert f'"{t}"' in order


def test_card_click_filters_map_and_show_all_clears():
    assert "Show all hazards" in HTML
    assert 'setHazardType("")' in JS
    assert 'state.hazardType === t ? "" : (t || "")' in JS
    assert "!state.hazardType || capHazard(p) === state.hazardType" in JS
    assert "!state.hazardType || f.properties.htype === state.hazardType" in JS
    assert "p.htype !== state.hazardType" in JS


# AC3 wiring ---------------------------------------------------------------------------
def test_countries_line_top_and_more_list():
    assert "Mostly in:" in JS
    assert "isPhone() ? 3 : 5" in JS
    assert '" more</button>' in JS
    assert 'id="countries-panel"' in HTML
    assert "zoomCountry" in JS and "data-cc" in JS


# AC5: phone -----------------------------------------------------------------------------
def test_phone_cards_start_collapsed_and_fold_on_move_or_panel():
    assert "if (isPhone()) setCollapsed(true);" in JS
    assert 'map.on("dragstart", foldCardsOnPhone)' in JS
    assert 'map.on("zoomstart"' in JS
    assert "foldCardsOnPhone();" in JS[JS.index("function openPanel(") :][:600]
    assert "Show figures" in HTML
    assert re.search(r"body\.cards-collapsed \.topbar \.main-card", CSS)


# Layout ------------------------------------------------------------------------------------
def test_search_in_row_under_cards():
    assert HTML.index('id="countries-line"') < HTML.index('id="search"')
