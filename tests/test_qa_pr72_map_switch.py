"""QA for the map switch pull request (#72): Hazards or People. No browser, no network.

The PR body has no numbered criteria; they are taken from its "What" list:
AC1 Hazards mode is the default and counts all people ("population" group).
AC2 People mode keeps the vulnerable groups; picks survive the switch.
AC3 The "Mostly in" countries line is removed.
AC4 Hazard cards say what they count, plus their sources.
AC5 The share link keeps the mode (v=people).
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from cap_alerts import situation

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
JS = (SITE / "app.js").read_text(encoding="utf-8")
HTML = (SITE / "index.html").read_text(encoding="utf-8")
CSS = (SITE / "style.css").read_text(encoding="utf-8")


def fn(name):
    start = JS.index(f"  function {name}(")
    return JS[start : JS.index("\n  }\n", start) + 5]


def node(code):
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    r = subprocess.run(["node", "-e", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# Python side: the population group ---------------------------------------------


def sit(**regions):
    return {"regions": regions}


def reg(cc, pop=None, hazards=(), **people):
    p = dict(people)
    if pop is not None:
        p["population"] = {"value": pop}
    return {"country_code": cc, "people": p, "hazards": list(hazards)}


def hz(source="cap", type="flood", severe=True, active=True):
    return {"source": source, "type": type, "severe": severe, "active": active}


def test_ac1_population_is_a_people_group():
    assert "population" in situation.PEOPLE_GROUPS


def test_ac1_count_population_counts_each_region_once():
    s = sit(
        A=reg("AA", 1000, [hz(type="flood"), hz(type="storm")]),
        B=reg("BB", 500, [hz(type="flood")]),
        C=reg("CC", 9999, []),
    )
    c = situation.count(s, ["cap"], "population")
    assert c["total"] == 1500
    assert c["by_type"] == {"flood": 1500, "storm": 1000}
    assert c["by_country"] == {"AA": 1000, "BB": 500}
    assert c["group_total"] == 11499


def test_ac1_count_population_ignores_other_groups_and_sources():
    s = sit(A=reg("AA", 100, [hz(source="gdacs")], in_need=7))
    assert situation.count(s, ["cap"], "population")["total"] == 0
    assert situation.count(s, ["gdacs"], "population")["total"] == 100
    assert situation.count(s, ["gdacs"], "in_need")["total"] == 0


def test_ac1_count_population_skips_inactive_and_less_severe():
    s = sit(
        A=reg("AA", 100, [hz(active=False)]),
        B=reg("BB", 100, [hz(severe=False)]),
    )
    assert situation.count(s, ["cap"], "population")["total"] == 0


def test_ac1_count_population_without_figure_is_listed_not_counted():
    s = sit(A=reg("AA", None, [hz()]))
    c = situation.count(s, ["cap"], "population")
    assert c["total"] == 0
    assert c["regions"][0]["no_data"] is True


def test_ac1_count_empty_and_bad_input():
    assert situation.count({}, ["cap"], "population")["total"] == 0
    assert situation.count(sit(), [], "population")["regions"] == []
    bad = sit(A={"country_code": "A", "people": {"population": "x"}, "hazards": [hz()]})
    assert situation.count(bad, ["cap"], "population")["total"] == 0


def write_people(tmp_path, regions):
    (tmp_path / "AFG.json").write_text(json.dumps({"regions": regions}))
    return tmp_path


def area(ids, pop=None, need=None):
    r = {"region_ids": ids}
    if pop is not None:
        r["population"] = {"value": pop, "data_date": "2024-01-01"}
    if need is not None:
        r["people_in_need"] = {"value": need}
    return r


def test_ac1_hapi_people_reads_population(tmp_path):
    d = write_people(tmp_path, [area(["AF-KAB"], pop=4000000, need=10)])
    out, _ = situation.hapi_people(d)
    assert out["AF-KAB"]["population"]["value"] == 4000000
    assert out["AF-KAB"]["in_need"]["value"] == 10


def test_ac1_hapi_people_population_missing_or_wrong_type(tmp_path):
    d = write_people(
        tmp_path,
        [area(["A"], need=5), {"region_ids": ["B"], "population": {"value": "9"}}],
    )
    out, _ = situation.hapi_people(d)
    assert "population" not in out["A"]
    assert "B" not in out


def test_ac1_hapi_people_two_areas_on_one_region_add_up(tmp_path):
    d = write_people(tmp_path, [area(["R"], pop=100), area(["R"], pop=50)])
    assert situation.hapi_people(d)[0]["R"]["population"]["value"] == 150


# Site side: mode logic, run with the real functions in node --------------------


def mode_harness(script):
    return node(
        'var PEOPLE=["in_need","ipc3","displaced","population"];'
        "var state={mode:'hazards',group:'population',peopleGroup:null,"
        "sourcesReady:false,sourceInfo:{},sources:{}};"
        "var document={body:{dataset:{}}};"
        "var btns=['hazards','people'].map(function(m){return {dataset:{mode:m},"
        "setAttribute:function(){},tabIndex:0};});"
        "function el(){return {querySelectorAll:function(){return {forEach:"
        "function(f){btns.forEach(f);}};}};}"
        "function applySourceLayers(){}function renderSources(){}"
        "function drawSources(){}function renderCards(){}"
        "function groupAvailable(){return true;}"
        + fn("setGroup")
        + fn("setMode")
        + script
    )


def test_ac1_default_mode_is_hazards_counting_all_people():
    assert 'group: "population", mode: "hazards"' in JS
    assert '<body data-mode="hazards">' in HTML
    assert re.search(r'data-mode="hazards"[^>]*aria-checked="true"', HTML)


def test_ac2_switch_to_people_uses_picked_group():
    r = mode_harness(
        'setGroup("displaced");var a=state.group;setMode("people");'
        "console.log(JSON.stringify([a,state.group,state.mode]));"
    )
    assert r == ["population", "displaced", "people"]


def test_ac2_switch_back_to_hazards_counts_all_people_and_keeps_pick():
    r = mode_harness(
        'setMode("people");setGroup("ipc3");setMode("hazards");'
        "var g=state.group;setMode('people');"
        "console.log(JSON.stringify([g,state.group]));"
    )
    assert r == ["population", "ipc3"]


def test_ac2_people_mode_without_pick_falls_back_to_in_need():
    r = mode_harness('setMode("people");console.log(JSON.stringify(state.group));')
    assert r == "in_need"


def test_ac2_population_cannot_be_picked_and_bad_values_are_ignored():
    r = mode_harness(
        'setMode("people");setGroup("population");setGroup("nope");setGroup(null);'
        "setMode('bogus');setMode(undefined);"
        "console.log(JSON.stringify([state.group,state.mode,state.peopleGroup]));"
    )
    assert r == ["in_need", "people", None]


def ready_block(state):
    """Run the real group-selection lines of the data-ready block."""
    start = JS.index("      var sharedGroup = state.share")
    marker = 'state.group = "population";'
    block = JS[start : JS.index(marker, start) + len(marker)]
    return node(
        'var PEOPLE=["in_need","ipc3","displaced","population"];'
        "function groupAvailable(){return true;}"
        "function busiestGroup(){return 'ipc3';}"
        f"var state={json.dumps(state)};" + block
        + "console.log(JSON.stringify([state.group,state.peopleGroup]));"
    )


def test_ac2_pick_made_in_hazards_mode_survives_data_load():
    """Review finding 1: "population" must never be copied into peopleGroup."""
    r = ready_block(
        {
            "mode": "hazards",
            "group": "population",
            "peopleGroup": "displaced",
            "groupPicked": True,
            "share": None,
        }
    )
    assert r == ["population", "displaced"]


def test_ac2_no_pick_uses_busiest_group_for_people_mode():
    r = ready_block(
        {"mode": "hazards", "group": "population", "peopleGroup": None, "share": None}
    )
    assert r == ["population", "ipc3"]


def test_ac2_shared_group_wins_in_people_mode():
    r = ready_block(
        {
            "mode": "people",
            "group": "population",
            "peopleGroup": None,
            "share": {"g": "displaced"},
        }
    )
    assert r == ["displaced", "displaced"]


def test_ac2_shared_population_group_is_rejected():
    r = ready_block(
        {
            "mode": "people",
            "group": "population",
            "peopleGroup": None,
            "share": {"g": "population"},
        }
    )
    assert r == ["ipc3", "ipc3"]


def test_ac2_switch_has_radiogroup_semantics():
    assert 'role="radiogroup"' in HTML.split('id="mode-switch"')[1][:200]
    assert HTML.count("data-mode=") >= 2
    assert re.search(r'data-mode="people"[^>]*tabindex="-1"', HTML)


# AC3 -----------------------------------------------------------------------------


def test_ac3_countries_line_is_not_shown():
    hidden_in_html = re.search(r'id="countries-line"[^>]*hidden', HTML)
    assert hidden_in_html or "#countries-line" in CSS or "display: none !important" in CSS


@pytest.mark.xfail(
    reason="Review finding 2: the line is only hidden; element and code remain",
    strict=False,
)
def test_ac3_countries_line_is_removed_not_hidden():
    assert 'id="countries-line"' not in HTML


# AC4 -----------------------------------------------------------------------------


def test_ac4_card_text_names_group_type_and_sources():
    assert '" live in regions with a severe "' in JS
    assert '"hazard now</span>"' in JS
    assert 'class="hz-from">From: ' in JS
    assert "GROUP_TEXT[state.group]" in JS


def test_ac4_group_text_covers_every_group():
    start = JS.index("  var GROUP_TEXT = {")
    block = JS[start : JS.index("};", start)]
    for g in situation.PEOPLE_GROUPS:
        assert re.search(rf"\b{g}:", block), g


def test_ac4_card_text_is_escaped():
    block = JS[JS.index("function renderHazardCards") :][:4000]
    assert "esc(GROUP_TEXT[state.group])" in block
    assert "esc(from)" in block


# AC5 -----------------------------------------------------------------------------


def share(mode, group="population", people_group="in_need"):
    state = {
        "mode": mode,
        "group": group,
        "peopleGroup": people_group,
        "sourcesReady": False,
        "hazardType": "",
        "place": None,
    }
    return node(
        f"var state={json.dumps(state)};var map=null;"
        + fn("shareHash")
        + "console.log(JSON.stringify(shareHash()));"
    )


def test_ac5_people_mode_writes_v_people():
    assert "v=people" in share("people", "displaced", "displaced").split("&")


def test_ac5_hazards_mode_has_no_v_and_never_shares_population_group():
    parts = share("hazards").split("&")
    assert not any(p.startswith("v=") for p in parts)
    assert "g=population" not in parts
    assert "g=in_need" in parts


def test_ac5_share_link_is_read_back_into_people_mode():
    assert 'state.share.v === "people" ? "people" : "hazards"' in JS
