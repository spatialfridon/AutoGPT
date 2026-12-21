"""QA for AGPT-91: NASA EONET storms and volcanoes (acceptance criteria 1-6)."""

import json
from datetime import datetime, timezone
from pathlib import Path

from cap_alerts import eonet
from cap_alerts.gdacs import RegionLocator

ROOT = Path(__file__).parent.parent
SAMPLE = (Path(__file__).parent / "samples" / "eonet" / "events.geojson").read_text()
NOW = datetime(2025, 12, 21, 12, 0, tzinfo=timezone.utc)


def square(x0, y0, x1, y1):
    return [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]


LOCATOR = RegionLocator(
    {
        "features": [
            {
                "properties": {"id": "TS-A", "cc": "TS", "name": "A"},
                "geometry": {"type": "Polygon", "coordinates": square(0, 0, 1, 1)},
            },
            {
                "properties": {"id": "TX-C", "cc": "TX", "name": "C"},
                "geometry": {"type": "Polygon", "coordinates": square(5, 5, 6, 6)},
            },
        ]
    }
)
PCODES = {"regions": {"TS-A": {"pcode": "TS01"}}}


def getter(body=SAMPLE):
    calls = []

    def get(url, accept, timeout):
        calls.append(url)
        if isinstance(body, Exception):
            raise body
        return body

    get.calls = calls
    return get


def gd(kind, eid, title, lon, lat, frm, to=None):
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [lon, lat]},
        "properties": {
            "eventtype": kind,
            "eventid": eid,
            "title": title,
            "fromdate": frm,
            "todate": to or frm,
        },
    }


def write_gdacs(out, feats):
    (out / "gdacs.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "features": feats})
    )


def run(tmp_path, body=SAMPLE, gdacs_feats=None):
    if gdacs_feats is not None:
        write_gdacs(tmp_path, gdacs_feats)
    get = getter(body)
    st = eonet.build(tmp_path, get, NOW, locator=LOCATOR, pcodes=PCODES)
    doc = json.loads((tmp_path / "eonet.json").read_text())
    return st, doc, get


def by_id(doc):
    return {r["id"]: r for r in doc["records"]}


# AC1
def test_ac1_terms_recorded_in_data_sources():
    text = (ROOT / "docs/research/data-sources.md").read_text()
    assert "NASA EONET" in text
    assert "not an official source for precise spatial or temporal data" in text


# AC2
def test_ac2_one_record_per_event_latest_geometry(tmp_path):
    st, doc, get = run(tmp_path)
    recs = by_id(doc)
    assert set(recs) == {"EONET_1", "EONET_2", "EONET_3"}  # wildfire dropped
    r = recs["EONET_1"]
    assert (r["lon"], r["lat"]) == (0.5, 0.5)
    assert r["date"] == "2025-12-21T00:00:00Z"
    assert r["category"] == "severeStorms"
    assert r["title"] == "Typhoon Man-yi"
    assert r["sources"] == [{"id": "JTWC", "url": "https://jtwc.example/1"}]
    assert recs["EONET_2"]["category"] == "volcanoes"
    assert get.calls == [eonet.FEED_URL]
    assert "status=open" in eonet.FEED_URL and "volcanoes" in eonet.FEED_URL


def test_ac2_polygon_geometry_uses_mean_point():
    body = json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "id": "P",
                        "title": "Poly",
                        "categories": [{"id": "volcanoes"}],
                        "date": "2025-12-21T00:00:00Z",
                    },
                    "geometry": {"type": "Polygon", "coordinates": square(0, 0, 2, 2)},
                }
            ],
        }
    )
    (r,) = eonet.parse_feed(body)
    assert (r["lon"], r["lat"]) == (1.0, 1.0)


# AC3
def test_ac3_source_signal_type_and_region_join(tmp_path):
    st, doc, _ = run(tmp_path)
    recs = by_id(doc)
    for r in recs.values():
        assert r["source"] == "NASA EONET"
        assert r["signal_type"] == "unofficial"
        assert r["data_date"] == r["date"]
    assert recs["EONET_1"]["region_id"] == "TS-A"
    assert recs["EONET_1"]["country_code"] == "TS"
    assert recs["EONET_1"]["pcode"] == "TS01"
    assert recs["EONET_2"]["region_id"] == "TX-C"
    assert recs["EONET_2"]["pcode"] is None  # no pcode known for TX-C


def test_ac3_storm_over_sea_is_not_joined(tmp_path):
    _, doc, _ = run(tmp_path)
    r = by_id(doc)["EONET_3"]
    assert r["region_id"] is None and r["country_code"] is None
    assert r["pcode"] is None


# AC4
def test_ac4_name_match_links_both_ways_without_merge(tmp_path):
    feats = [
        gd("TC", "11", "Green tropical cyclone MAN-YI-25", 90, 40, "2025-11-01T00:00:00Z"),
        gd("VO", "22", "Green alert for Etna volcano, Italy", 80, -40, "2025-12-21T00:00:00Z"),
        gd("TC", "33", "Orange tropical cyclone OTHER-25", 90, 40, "2025-11-01T00:00:00Z"),
    ]
    st, doc, _ = run(tmp_path, gdacs_feats=feats)
    recs = by_id(doc)
    assert recs["EONET_1"]["same_event"] == ["gdacs:TC:11"]
    assert recs["EONET_2"]["same_event"] == ["gdacs:VO:22"]
    assert recs["EONET_3"]["same_event"] == []
    g = json.loads((tmp_path / "gdacs.geojson").read_text())["features"]
    refs = {f["properties"]["eventid"]: f["properties"]["same_event"] for f in g}
    assert refs["11"] == ["eonet:EONET_1"]
    assert refs["22"] == ["eonet:EONET_2"]
    assert refs["33"] == []
    assert len(g) == 3 and len(doc["records"]) == 3  # both kept, no merge
    assert st["same_event_pairs"] == 2


def test_ac4_distance_and_date_within_limits_links(tmp_path):
    # EONET_3 at (50,-20) on 2025-12-21T06; GDACS ~50 km away, 1 day before
    feats = [
        gd("TC", "5", "Orange tropical cyclone ZZZ-25", 50.5, -20.0, "2025-12-20T06:00:00Z")
    ]
    _, doc, _ = run(tmp_path, gdacs_feats=feats)
    assert by_id(doc)["EONET_3"]["same_event"] == ["gdacs:TC:5"]


def test_ac4_too_far_too_late_or_wrong_type_does_not_link(tmp_path):
    feats = [
        gd("TC", "6", "Orange tropical cyclone AAA-25", 55.0, -20.0, "2025-12-21T00:00:00Z"),
        gd("TC", "7", "Orange tropical cyclone BBB-25", 50.2, -20.0, "2025-12-10T00:00:00Z"),
        gd("EQ", "8", "Earthquake", 50.2, -20.0, "2025-12-21T00:00:00Z"),
    ]
    _, doc, _ = run(tmp_path, gdacs_feats=feats)
    assert by_id(doc)["EONET_3"]["same_event"] == []


def test_ac4_limits_are_300_km_and_2_days():
    assert eonet.SAME_EVENT_KM == 300 and eonet.SAME_EVENT_DAYS == 2


# AC5
def test_ac5_status_block(tmp_path):
    st, doc, _ = run(tmp_path)
    assert st["ok"] is True and st["error"] is None
    assert st["records"] == 3
    assert st["countries"] == 2
    assert st["joined"] == 2
    assert st["share_joined"] == round(2 / 3, 3)
    assert st["data_date"] == "2025-12-21T06:00:00Z"
    assert doc["data_date"] == st["data_date"]


def test_ac5_fetch_build_puts_eonet_in_status_json():
    src = (ROOT / "cap_alerts" / "fetch.py").read_text()
    assert 'status["eonet"] = eonet.build(' in src


# AC6
def test_ac6_feed_failure_does_not_raise(tmp_path):
    st, doc, _ = run(tmp_path, body=ConnectionError("down"))
    assert st["ok"] is False and "down" in st["error"]
    assert doc["records"] == [] and st["records"] == 0


def test_ac6_bad_payloads_do_not_raise(tmp_path):
    for body in ["", "not json", "[]", '{"type":"Other"}', "null"]:
        st, doc, _ = run(tmp_path, body=body)
        assert st["ok"] is False and doc["records"] == []


def test_ac6_empty_feed_is_ok(tmp_path):
    st, doc, _ = run(tmp_path, body='{"type":"FeatureCollection","features":[]}')
    assert st["ok"] is True and st["records"] == 0 and st["share_joined"] == 0.0


def test_ac6_missing_gdacs_file_does_not_break(tmp_path):
    st, doc, _ = run(tmp_path)
    assert st["ok"] is True and "same_event_error" in st
    assert len(doc["records"]) == 3


def test_edge_malformed_features_skipped():
    cat = [{"id": "volcanoes"}]
    body = json.dumps(
        {
            "type": "FeatureCollection",
            "features": [
                None,
                {"properties": {}, "geometry": None},
                {
                    "type": "Feature",
                    "properties": {"id": "X", "categories": cat, "date": "bad"},
                    "geometry": {"type": "Point", "coordinates": [1, 1]},
                },
                {
                    "type": "Feature",
                    "properties": {
                        "id": "Y",
                        "categories": cat,
                        "date": "2025-12-21T00:00:00Z",
                    },
                    "geometry": {"type": "Point", "coordinates": []},
                },
            ],
        }
    )
    assert eonet.parse_feed(body) == []
