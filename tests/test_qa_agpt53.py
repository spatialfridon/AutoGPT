"""QA checks for AGPT-53 (GDACS), written from the acceptance criteria."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cap_alerts import gdacs

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parents[1]
NO_REGIONS = {"features": []}


def item(
    etype="EQ",
    eid="1",
    current="true",
    todate="Sun, 20 Dec 2026 01:00:00 GMT",
    lat="0.5",
    lon="0.5",
):
    return (
        "<item><title>t</title>"
        f"<gdacs:iscurrent>{current}</gdacs:iscurrent>"
        "<gdacs:fromdate>Sat, 19 Dec 2026 01:00:00 GMT</gdacs:fromdate>"
        f"<gdacs:todate>{todate}</gdacs:todate>"
        "<gdacs:datemodified>Sun, 20 Dec 2026 03:00:00 GMT</gdacs:datemodified>"
        f"<geo:Point><geo:lat>{lat}</geo:lat><geo:long>{lon}</geo:long></geo:Point>"
        f"<gdacs:eventtype>{etype}</gdacs:eventtype>"
        "<gdacs:alertlevel>Green</gdacs:alertlevel>"
        f"<gdacs:eventid>{eid}</gdacs:eventid></item>"
    )


def feed(*items):
    return (
        '<rss xmlns:gdacs="http://www.gdacs.org" '
        'xmlns:geo="http://www.w3.org/2003/01/geo/wgs84_pos#"><channel>'
        + "".join(items)
        + "</channel></rss>"
    )


def ids(xml):
    return sorted(f["properties"]["eventid"] for f in gdacs.parse_feed(xml, NOW))


# Criterion 1: types and 24-hour window
@pytest.mark.parametrize("t", ["EQ", "TC", "FL", "VO", "DR", "WF"])
def test_each_wanted_type_is_kept(t):
    assert ids(feed(item(etype=t))) == ["1"]


@pytest.mark.parametrize("t", ["", "XX", "eq", "ST"])
def test_other_or_malformed_types_are_dropped(t):
    assert ids(feed(item(etype=t))) == []


def test_window_edges():
    inside = item(eid="a", current="false", todate="Sat, 19 Dec 2026 12:01:00 GMT")
    outside = item(eid="b", current="false", todate="Sat, 19 Dec 2026 11:59:00 GMT")
    assert ids(feed(inside, outside)) == ["a"]


def test_active_event_kept_even_if_old_end_date():
    old = item(current="true", todate="Thu, 01 Jan 2026 00:00:00 GMT")
    assert ids(feed(old)) == ["1"]


def test_ended_event_without_end_date_dropped():
    assert ids(feed(item(current="false", todate=""))) == []


def test_bad_coordinates_or_missing_id_skipped():
    assert ids(feed(item(lat="abc"), item(eid="", lat="1"))) == []


def test_empty_feed_gives_no_events():
    assert gdacs.parse_feed(feed(), NOW) == []


# Criterion 2: one request, terms recorded
def test_single_request_even_for_empty_feed(tmp_path):
    calls = []

    def get(url, accept, timeout):
        calls.append(url)
        return feed()

    s = gdacs.build(tmp_path, get, NOW, gdacs.RegionLocator(NO_REGIONS))
    assert len(calls) == 1 and s["requests"] == 1 and s["share_joined"] == 0.0


def test_terms_recorded_in_data_sources():
    text = (ROOT / "docs" / "research" / "data-sources.md").read_text()
    assert "GDACS" in text and "termofuse" in text


# Criterion 3: structured fields, link, no entity expansion
def test_link_is_built_from_ids_and_encoded():
    f = gdacs.parse_feed(feed(item(eid="12&amp;x=1")), NOW)[0]["properties"]
    assert f["url"].startswith("https://www.gdacs.org/report.aspx?")
    assert f["url"].count("&") == 1  # only the separator between the two params


def test_xml_entities_are_not_resolved(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text("TOPSECRET")
    doctype = f'<!DOCTYPE r [<!ENTITY x SYSTEM "file://{secret}">]>'
    xml = '<?xml version="1.0"?>' + doctype
    xml += feed(item()).replace("<title>t</title>", "<title>&x;</title>")
    out = gdacs.parse_feed(xml, NOW)
    assert all("TOPSECRET" not in json.dumps(f) for f in out)


# Criterion 4: join with the real region outlines
def test_real_boundaries_place_a_known_point():
    loc = gdacs.default_locator()
    r = loc.locate(139.69, 35.69)  # Tokyo
    assert r is not None and r["cc"] == "JP"
    assert loc.locate(-30.0, -40.0) is None  # open South Atlantic


# Criterion 5: status entry, failure does not stop alerts
def test_status_entry_keys(tmp_path):
    s = gdacs.build(
        tmp_path, lambda *a: feed(item()), NOW, gdacs.RegionLocator(NO_REGIONS)
    )
    for k in ("requests", "records", "ok", "error", "joined", "share_joined"):
        assert k in s
    assert s["records"] == 1 and s["joined"] == 0 and s["share_joined"] == 0.0


@pytest.mark.parametrize("body", ["", "not xml", 123, None])
def test_garbage_response_never_raises(tmp_path, body):
    s = gdacs.build(tmp_path, lambda *a: body, NOW, gdacs.RegionLocator(NO_REGIONS))
    assert s["ok"] is False and s["error"]
    assert json.loads((tmp_path / "gdacs.geojson").read_text())["features"] == []


def test_gdacs_failure_does_not_stop_alert_build(tmp_path):
    from test_fetcher import run

    status, geo, _ = run(tmp_path, {gdacs.FEED_URL: TimeoutError("down")})
    assert status["gdacs"]["ok"] is False
    assert geo["type"] == "FeatureCollection"
    on_disk = json.loads((tmp_path / "data" / "status.json").read_text())
    assert on_disk["gdacs"]["requests"] == 1
