"""QA for the share link pull request (#68). No browser, no network.
Pure functions run in Node when it is installed; the rest are static checks."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1] / "site"
HTML = (SITE / "index.html").read_text(encoding="utf-8")
JS = (SITE / "app.js").read_text(encoding="utf-8")
CSS = (SITE / "style.css").read_text(encoding="utf-8")


def fn(name):
    start = JS.index(f"  function {name}(")
    return JS[start : JS.index("\n  }\n", start) + 5]


def node(script):
    if not shutil.which("node"):
        pytest.skip("node is not installed")
    r = subprocess.run(
        ["node", "-e", script], capture_output=True, text=True, check=True
    )
    return json.loads(r.stdout)


def read_share(hash_):
    code = (
        "var window = " + json.dumps({"location": {"hash": hash_}}) + ";"
        + fn("readShare")
        + "console.log(JSON.stringify(readShare()));"
    )
    return node(code)


# AC1 ---------------------------------------------------------------------------


def test_ac1_share_button_and_copy_panel_in_html():
    assert 'id="share-btn"' in HTML and 'aria-label="Share this view"' in HTML
    assert "Copy this link" in HTML
    assert re.search(r'<input[^>]*id="share-link"[^>]*readonly', HTML)


def test_ac1_desktop_copies_and_toasts_exact_text():
    body = fn("shareView")
    assert "navigator.clipboard.writeText(url)" in body
    assert "Link copied. It opens the map as you see it now." in body


def test_ac1_failed_copy_falls_back_to_selected_panel():
    body = fn("shareView")
    assert "}, fallback)" in body  # rejection handler
    assert "else fallback()" in body  # no clipboard API
    assert 'openPanel("share-panel")' in body
    assert 'el("share-link").select()' in body
    assert 'el("share-btn").addEventListener("click", shareView)' in JS


# AC2 ---------------------------------------------------------------------------


def test_ac2_phone_uses_web_share_with_title_and_text():
    body = fn("shareView")
    assert "max-width: 767px" in body
    assert "navigator.share(" in body
    assert 'title: "Zarzari"' in body
    assert 'text: (line ? line + ". " : "") + SHARE_TEXT' in body
    assert (
        'SHARE_TEXT = "Zarzari combines official warnings with automatic and '
        'model-based signals. Every item shows its source."'
    ) in JS


def test_ac2_share_sheet_behaviour_in_node():
    s = JS.index("  var SHARE_TEXT")
    code = (
        "var calls = [];"
        "(function (navigator, window) {"
        "function el() { return {textContent: ' 3 severe alerts in 2 countries '}; }"
        "function shareUrl() { return 'U'; }"
        + JS[s : JS.index("\n", s)]
        + fn("shareView")
        + "shareView();})("
        "{share: function (o) { calls.push(o); return Promise.resolve(); }},"
        "{matchMedia: function () { return {matches: true}; }});"
        "console.log(JSON.stringify(calls));"
    )
    calls = node(code)
    assert calls[0]["title"] == "Zarzari"
    assert calls[0]["text"].startswith(
        "3 severe alerts in 2 countries. Zarzari combines"
    )
    assert calls[0]["url"] == "U"


# AC3 ---------------------------------------------------------------------------


def test_ac3_no_hash_or_plain_anchor_is_the_normal_view():
    assert read_share("") is None
    assert read_share("#") is None
    assert read_share("#about") is None


def test_ac3_parses_all_fields():
    s = read_share("#g=people&s=cap,gdacs&l=0&h=Flood&p=ID.1&m=4.50/10.0000/-20.0000")
    assert s["g"] == "people" and s["s"] == "cap,gdacs" and s["l"] == "0"
    assert s["h"] == "Flood" and s["p"] == "ID.1"
    assert s["map"] == {"zoom": 4.5, "center": [-20, 10]}


@pytest.mark.parametrize("m", ["abc", "1/2", "4/95/0", "4/0/200", "4/x/1", "4/1/2/3"])
def test_ac3_bad_map_position_is_ignored(m):
    s = read_share(f"#g=people&m={m}")
    assert s["g"] == "people"
    assert not s.get("map")


def test_ac3_zoom_is_clamped():
    assert read_share("#m=99/0/0")["map"]["zoom"] == 14
    assert read_share("#m=-5/0/0")["map"]["zoom"] == 1


def test_ac3_bad_escape_does_not_throw():
    s = read_share("#g=%E0%A4%A&l=1")
    assert s["l"] == "1" and "g" not in s


def test_ac3_unknown_and_unavailable_sources_are_ignored():
    code = (
        "var state = {share: {s: 'cap,bogus,gdacs'}, sourceInfo: {cap: {available: true},"
        " gdacs: {available: false}, usgs: {available: true}}, sources: {}, lessSevere: true};"
        "var SOURCE_ROWS = [{id: 'cap'}, {id: 'gdacs'}, {id: 'usgs'}];"
        + fn("applyShareSources")
        + "applyShareSources(); console.log(JSON.stringify([state.sources, state.lessSevere]));"
    )
    sources, _ = node(code)
    assert sources == {"cap": True, "gdacs": False, "usgs": False}


def test_ac3_link_without_ticks_keeps_saved_ticks_and_less_flag():
    code = (
        "var state = {share: {g: 'people'}, sourceInfo: {cap: {available: true}},"
        " sources: {cap: true}, lessSevere: true};"
        "var SOURCE_ROWS = [{id: 'cap'}];"
        + fn("applyShareSources")
        + "applyShareSources(); console.log(JSON.stringify([state.sources, state.lessSevere]));"
    )
    assert node(code) == [{"cap": True}, True]


def test_ac3_unknown_hazard_and_place_are_guarded():
    body = fn("applyShareView")
    assert "HZ_NAME[sh.h]" in body and "state.admin1[sh.p]" in body
    assert "map.jumpTo(sh.map)" in body
    assert "state.share = null" in body


def test_ac3_map_starts_at_shared_position():
    assert re.search(r"state\.share\.map|share && state\.share", JS)


# AC4 ---------------------------------------------------------------------------


def test_ac4_address_bar_updates_without_reload():
    body = fn("syncUrl")
    assert "history.replaceState" in body
    assert "location.href" not in body and "location.hash =" not in body
    assert 'map.on("moveend", syncUrl)' in JS
    assert len(re.findall(r"syncUrl\(\)", JS)) >= 4


def test_ac4_hash_roundtrip_in_node():
    code = (
        "var state = {group: 'people', sourcesReady: true, lessSevere: false,"
        " hazardType: 'Flood & Fire', place: {view: true, place: {key: 'ID 1'}},"
        " sourceInfo: {cap: {available: true}, gdacs: {available: false}},"
        " sources: {cap: true, gdacs: true}};"
        "var SOURCE_ROWS = [{id: 'cap'}, {id: 'gdacs'}];"
        "var map = {getCenter: function () { return {lat: 1.23456, lng: -7.65432}; },"
        " getZoom: function () { return 3.456; }};"
        "var window = {location: {hash: ''}};"
        + fn("shareHash")
        + fn("readShare")
        + "window.location.hash = '#' + shareHash(); var r = readShare();"
        "console.log(JSON.stringify([shareHash(), r]));"
    )
    h, r = node(code)
    assert h == "g=people&s=cap&l=0&h=Flood%20%26%20Fire&p=ID%201&m=3.46/1.2346/-7.6543"
    assert r["h"] == "Flood & Fire" and r["p"] == "ID 1" and r["s"] == "cap"
    assert r["map"] == {"zoom": 3.46, "center": [-7.6543, 1.2346]}


def test_ac4_no_url_update_before_view_is_ready_or_while_share_pending():
    body = fn("syncUrl")
    assert "state.share" in body and "state.sourcesReady" in body
    assert "state.ready" in body


# Misc --------------------------------------------------------------------------


def test_share_code_makes_no_network_calls():
    body = fn("shareView") + fn("shareHash") + fn("syncUrl")
    for word in ("fetch(", "XMLHttpRequest", "sendBeacon"):
        assert word not in body


def test_share_styles_exist():
    assert ".share-btn" in CSS and ".share-link" in CSS
