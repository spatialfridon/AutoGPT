"""USGS earthquakes (AGPT-90): records, region join, GDACS links, status, failures."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cap_alerts import usgs
from cap_alerts.gdacs import RegionLocator

ROOT = Path(__file__).parent.parent
SAMPLE = (Path(__file__).parent / "samples" / "usgs" / "4.5_week.geojson").read_text()
NOW = datetime(2025, 12, 21, 12, 30, tzinfo=timezone.utc)
GENERATED = "2025-12-21T12:00:00Z"  # metadata.generated in the sample


def square(x0, y0, x1, y1):
    return [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]


BOUNDARIES = {
    "features": [
        {
            "properties": {"id": "TS-A", "cc": "TS", "name": "A"},
            "geometry": {"type": "Polygon", "coordinates": square(0, 0, 1, 1)},
        },
        {
            "properties": {"id": "TS-B", "cc": "TS", "name": "B"},
            "geometry": {"type": "Polygon", "coordinates": square(0, 1, 1, 2)},
        },
        {
            "properties": {"id": "TX-C", "cc": "TX", "name": "C"},
            "geometry": {"type": "Polygon", "coordinates": square(5, 5, 6, 6)},
        },
    ]
}
PCODES = {"regions": {"TS-A": {"pcode": "TS01"}}}


class Feed:
    def __init__(self, body=SAMPLE):
        self.body = body
        self.calls = []

    def __call__(self, url, accept, timeout):
        self.calls.append(url)
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


def gdacs_quake(eventid, lon, lat, fromdate, eventtype="EQ"):
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": {
            "eventtype": eventtype,
            "eventid": eventid,
            "fromdate": fromdate,
            "source": "GDACS",
        },
    }


def write_gdacs(out, features):
    (out / "gdacs.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": features})
    )


def run(out, body=SAMPLE, gdacs_features=None):
    if gdacs_features is not None:
        write_gdacs(out, gdacs_features)
    feed = Feed(body)
    status = usgs.build(
        out, feed, NOW, locator=RegionLocator(BOUNDARIES), pcodes=PCODES
    )
    doc = json.loads((out / "earthquakes.json").read_text())
    return status, doc, feed


def recs(doc):
    return {r["id"]: r for r in doc["records"]}


# AC1 terms recorded -------------------------------------------------------------
def test_ac1_terms_recorded_in_data_sources_doc():
    text = (ROOT / "docs" / "research" / "data-sources.md").read_text()
    row = next(line for line in text.splitlines() if "USGS Earthquake" in line)
    assert "public domain" in row
    assert "credit" in row.lower()
    assert "event page" in row


def test_ac1_licence_travels_with_the_data(tmp_path):
    status, doc, _ = run(tmp_path)
    assert "public domain" in doc["licence"]
    assert "public domain" in status["licence"]


# AC2 records ---------------------------------------------------------------------
def test_ac2_one_request_to_the_summary_feed(tmp_path):
    status, _, feed = run(tmp_path)
    assert feed.calls == [usgs.FEED_URL]
    assert usgs.FEED_URL.endswith("/summary/4.5_week.geojson")
    assert status["requests"] == 1


def test_ac2_file_is_written_with_one_record_per_event(tmp_path):
    _, doc, _ = run(tmp_path)
    # us1001 appears twice (kept once); us1005 has no point (skipped).
    assert sorted(recs(doc)) == ["us1001", "us1002", "us1003", "us1004"]
    assert len(doc["records"]) == 4


def test_ac2_record_fields(tmp_path):
    _, doc, _ = run(tmp_path)
    r = recs(doc)["us1001"]
    assert r["magnitude"] == 6.1
    assert r["place"] == "5 km N of Test A"
    assert r["time"] == "2025-12-21T10:00:00Z"
    assert r["depth_km"] == 10.5
    assert r["alert"] == "yellow"
    assert r["tsunami"] is True
    assert r["url"] == "https://earthquake.usgs.gov/earthquakes/eventpage/us1001"


def test_ac2_empty_alert_and_no_tsunami(tmp_path):
    _, doc, _ = run(tmp_path)
    r = recs(doc)["us1002"]
    assert r["alert"] == ""
    assert r["tsunami"] is False


def test_ac2_missing_depth_and_time_do_not_break(tmp_path):
    _, doc, _ = run(tmp_path)
    r = recs(doc)["us1004"]
    assert r["depth_km"] is None
    assert r["time"] == ""


def test_ac2_every_record_links_to_its_event_page(tmp_path):
    _, doc, _ = run(tmp_path)
    urls = [r["url"] for r in doc["records"]]
    assert all(u.startswith("https://earthquake.usgs.gov/") for u in urls)


# AC3 source, signal type, data date, region join ---------------------------------
def test_ac3_source_signal_type_and_data_date(tmp_path):
    _, doc, _ = run(tmp_path)
    assert doc["records"]
    for r in doc["records"]:
        assert r["source"] == "USGS Earthquake Hazards Program"
        assert r["signal_type"] == "automatic"
        assert r["data_date"] == GENERATED


def test_ac3_point_in_polygon_join(tmp_path):
    _, doc, _ = run(tmp_path)
    r = recs(doc)["us1001"]
    assert (r["region_id"], r["country_code"], r["pcode"]) == ("TS-A", "TS", "TS01")
    # A region without a pcode entry joins with pcode None.
    r = recs(doc)["us1004"]
    assert (r["region_id"], r["country_code"], r["pcode"]) == ("TS-B", "TS", None)


def test_ac3_offshore_event_has_null_region_and_is_not_joined(tmp_path):
    status, doc, _ = run(tmp_path)
    r = recs(doc)["us1002"]
    assert r["region_id"] is None
    assert r["country_code"] is None
    assert r["pcode"] is None
    assert status["joined"] == 3 and status["records"] == 4


def test_ac3_default_locator_joins_on_real_boundaries(tmp_path):
    # Real admin1 boundaries: a point in Ankara joins, mid-Pacific does not.
    body = json.dumps(
        {
            "type": "FeatureCollection",
            "metadata": {"generated": 1766318400000},
            "features": [
                {
                    "id": "a",
                    "properties": {"mag": 5, "time": 1766311200000},
                    "geometry": {"type": "Point", "coordinates": [32.85, 39.93, 5]},
                },
                {
                    "id": "b",
                    "properties": {"mag": 5, "time": 1766311200000},
                    "geometry": {"type": "Point", "coordinates": [-150, -30, 5]},
                },
            ],
        }
    )
    status = usgs.build(tmp_path, Feed(body), NOW)
    doc = json.loads((tmp_path / "earthquakes.json").read_text())
    r = recs(doc)
    assert r["a"]["country_code"] == "TR" and r["a"]["region_id"]
    assert r["b"]["region_id"] is None
    assert status["joined"] == 1


# AC4 same-event links ------------------------------------------------------------
def test_ac4_matching_gdacs_quake_is_linked_both_ways(tmp_path):
    # 10 minutes later and about 25 km away from us1001.
    g = gdacs_quake("G1", 0.5, 0.72, "2025-12-21T10:10:00Z")
    status, doc, _ = run(tmp_path, gdacs_features=[g])
    gd = json.loads((tmp_path / "gdacs.geojson").read_text())
    gp = gd["features"][0]["properties"]
    assert recs(doc)["us1001"]["same_event"] == ["gdacs:EQ:G1"]
    assert gp["same_event"] == ["usgs:us1001"]
    assert status["same_event_pairs"] == 1


def test_ac4_records_are_not_merged_or_double_counted(tmp_path):
    g = gdacs_quake("G1", 0.5, 0.72, "2025-12-21T10:10:00Z")
    status, doc, _ = run(tmp_path, gdacs_features=[g])
    gd = json.loads((tmp_path / "gdacs.geojson").read_text())
    assert len(gd["features"]) == 1
    assert gd["features"][0]["properties"]["source"] == "GDACS"
    assert gd["features"][0]["geometry"]["coordinates"] == [0.5, 0.72]
    assert len(doc["records"]) == status["records"] == 4
    assert recs(doc)["us1001"]["source"] == "USGS Earthquake Hazards Program"


@pytest.mark.parametrize(
    "lon,lat,fromdate,linked",
    [
        (0.5, 0.5, "2025-12-21T10:30:00Z", True),  # exactly 30 min
        (0.5, 0.5, "2025-12-21T09:30:00Z", True),  # 30 min earlier
        (0.5, 0.5, "2025-12-21T10:31:00Z", False),  # 31 min
        (0.5, 1.3, "2025-12-21T10:00:00Z", True),  # about 89 km
        (0.5, 1.5, "2025-12-21T10:00:00Z", False),  # about 111 km
    ],
)
def test_ac4_thresholds(tmp_path, lon, lat, fromdate, linked):
    g = gdacs_quake("G1", lon, lat, fromdate)
    _, doc, _ = run(tmp_path, gdacs_features=[g])
    # Look only at us1001; us1004 (no time) must never link.
    assert bool(recs(doc)["us1001"]["same_event"]) is linked
    assert recs(doc)["us1004"]["same_event"] == []


def test_ac4_non_earthquake_gdacs_events_are_ignored(tmp_path):
    g = gdacs_quake("F1", 0.5, 0.5, "2025-12-21T10:00:00Z", eventtype="FL")
    status, doc, _ = run(tmp_path, gdacs_features=[g])
    gd = json.loads((tmp_path / "gdacs.geojson").read_text())
    assert recs(doc)["us1001"]["same_event"] == []
    assert "same_event" not in gd["features"][0]["properties"]
    assert status["same_event_pairs"] == 0


def test_ac4_no_match_leaves_empty_same_event(tmp_path):
    g = gdacs_quake("G9", 5.5, 5.5, "2025-12-21T10:00:00Z")  # right place, wrong day
    _, doc, _ = run(tmp_path, gdacs_features=[g])
    assert all(r["same_event"] == [] for r in doc["records"])


def test_ac4_gdacs_quake_may_match_several_usgs_events(tmp_path):
    body = json.dumps(
        {
            "type": "FeatureCollection",
            "metadata": {"generated": 1766318400000},
            "features": [
                {
                    "id": i,
                    "properties": {"mag": 5, "time": 1766311200000},
                    "geometry": {"type": "Point", "coordinates": [0.5, 0.5, 1]},
                }
                for i in ("x1", "x2")
            ],
        }
    )
    g = gdacs_quake("G1", 0.5, 0.5, "2025-12-21T10:00:00Z")
    _, doc, _ = run(tmp_path, body=body, gdacs_features=[g])
    gd = json.loads((tmp_path / "gdacs.geojson").read_text())
    assert sorted(gd["features"][0]["properties"]["same_event"]) == [
        "usgs:x1",
        "usgs:x2",
    ]


def test_ac4_distance_helper():
    assert usgs.distance_km(0, 0, 0, 0) == 0
    assert usgs.distance_km(0, 0, 0, 1) == pytest.approx(111.19, abs=0.1)
    assert usgs.distance_km(179.5, 0, -179.5, 0) == pytest.approx(111.19, abs=0.1)


# AC5 status block ----------------------------------------------------------------
def test_ac5_status_block(tmp_path):
    status, _, _ = run(tmp_path)
    assert status["records"] == 4
    assert status["countries"] == 2  # TS (us1001, us1004) and TX (us1003)
    assert status["joined"] == 3
    assert status["share_joined"] == 0.75
    assert status["data_date"] == GENERATED
    assert status["ok"] is True
    assert status["error"] is None


def test_ac5_fetch_writes_usgs_block_to_status_json():
    src = (ROOT / "cap_alerts" / "fetch.py").read_text()
    assert 'status["usgs"] = usgs.build(' in src
    assert src.index('status["gdacs"] = gdacs.build(') < src.index(
        'status["usgs"] = usgs.build('
    )


# AC6 failures never break the build ----------------------------------------------
@pytest.mark.parametrize(
    "body",
    [
        TimeoutError("timed out"),
        ConnectionError("down"),
        "not json at all",
        "[]",
        json.dumps({"type": "Feature"}),
        "",
    ],
)
def test_ac6_feed_failure_gives_empty_file_and_ok_false(tmp_path, body):
    status, doc, _ = run(tmp_path, body=body)
    assert status["ok"] is False
    assert status["error"]
    assert status["records"] == 0
    assert status["share_joined"] == 0.0
    assert doc["records"] == []


def test_ac6_failure_leaves_gdacs_file_unlinked(tmp_path):
    g = gdacs_quake("G1", 0.5, 0.5, "2025-12-21T10:00:00Z")
    run(tmp_path, body=TimeoutError("x"), gdacs_features=[g])
    gd = json.loads((tmp_path / "gdacs.geojson").read_text())
    assert gd["features"][0]["properties"]["same_event"] == []


def test_ac6_empty_feed_is_ok_with_no_records(tmp_path):
    body = json.dumps(
        {"type": "FeatureCollection", "metadata": {"generated": 1}, "features": []}
    )
    status, doc, _ = run(tmp_path, body=body)
    assert status["ok"] is True and status["records"] == 0
    assert doc["records"] == []


def test_ac6_missing_gdacs_file_is_recorded_but_does_not_raise(tmp_path):
    status, doc, _ = run(tmp_path)  # no gdacs.geojson written
    assert status["ok"] is True
    assert "same_event_error" in status
    assert len(doc["records"]) == 4


def test_ac6_unreadable_gdacs_file_is_recorded(tmp_path):
    (tmp_path / "gdacs.geojson").write_text("{broken")
    status, _, _ = run(tmp_path)
    assert "same_event_error" in status
    assert status["ok"] is True


def test_ac6_gdacs_feature_without_geometry_does_not_break_the_build(tmp_path):
    g = {
        "type": "Feature",
        "geometry": None,
        "properties": {
            "eventtype": "EQ",
            "eventid": "G2",
            "fromdate": "2025-12-21T10:00:00Z",
        },
    }
    status, doc, _ = run(tmp_path, gdacs_features=[g])
    assert status["ok"] is True
    assert len(doc["records"]) == 4
