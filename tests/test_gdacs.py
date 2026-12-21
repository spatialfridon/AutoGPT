"""GDACS automatic alerts: one feed request, kept events, region join, status."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cap_alerts import gdacs

SAMPLE = (Path(__file__).parent / "samples" / "gdacs" / "rss.xml").read_text()
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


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
            "geometry": {
                "type": "MultiPolygon",
                "coordinates": [square(0, 1, 1, 2), square(5, 5, 6, 6)],
            },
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


@pytest.fixture
def result(tmp_path):
    feed = Feed()
    status = gdacs.build(
        tmp_path, feed, NOW, locator=gdacs.RegionLocator(BOUNDARIES), pcodes=PCODES
    )
    data = json.loads((tmp_path / "gdacs.geojson").read_text())
    return status, data, feed


def by_id(data):
    return {f["properties"]["eventid"]: f["properties"] for f in data["features"]}


def test_one_request_per_build(result):
    status, _, feed = result
    assert feed.calls == [gdacs.FEED_URL]
    assert status["requests"] == 1


def test_keeps_current_and_last_24_hours_only(result):
    _, data, _ = result
    # 1003 ended 18 hours ago; 1004 ended weeks ago; 1006 is not a kept type.
    assert sorted(by_id(data)) == ["1001", "1002", "1003", "1005"]


def test_duplicate_events_are_kept_once(result):
    _, data, _ = result
    ids = [f["properties"]["eventid"] for f in data["features"]]
    assert ids.count("1001") == 1


def test_event_keeps_link_level_type_dates_source_and_data_date(result):
    eq = by_id(result[1])["1001"]
    assert eq["url"] == "https://www.gdacs.org/report.aspx?eventtype=EQ&eventid=1001"
    assert eq["alertlevel"] == "Orange"
    assert eq["eventtype"] == "EQ"
    assert eq["fromdate"] == "2026-12-20T01:00:18Z"
    assert eq["todate"] == "2026-12-20T01:00:18Z"
    assert eq["source"] == "GDACS"
    assert eq["data_date"] == "2026-12-20T03:06:51Z"
    assert eq["glide"] == "EQ-2026-000001-TST"
    assert eq["note"].startswith("Automatic, not reviewed by experts")


def test_all_types_and_links_pass_the_spec_check(result):
    for f in result[1]["features"]:
        assert f["properties"]["eventtype"] in gdacs.TYPES
        assert f["properties"]["url"].startswith("https://www.gdacs.org/")


def test_events_are_joined_to_regions_by_point(result):
    events = by_id(result[1])
    assert events["1001"]["region_id"] == "TS-A"
    assert events["1001"]["country_code"] == "TS"
    assert events["1001"]["pcode"] == "TS01"
    assert events["1005"]["region_id"] == "TS-B"
    assert events["1005"]["pcode"] is None  # region without a P-code
    assert events["1002"]["region_id"] is None  # at sea


def test_status_counts_and_share_joined(result):
    status = result[0]
    assert status["ok"] is True and status["error"] is None
    assert status["records"] == 4
    assert status["joined"] == 3
    assert status["share_joined"] == 0.75
    assert status["data_date"] == "2026-12-20T06:00:00Z"
    assert status["by_type"]["EQ"] == 2


def test_failed_feed_is_reported_not_raised(tmp_path):
    status = gdacs.build(
        tmp_path, Feed(TimeoutError("timed out")), NOW, gdacs.RegionLocator(BOUNDARIES)
    )
    assert status["ok"] is False
    assert "timed out" in status["error"]
    assert status["records"] == 0
    data = json.loads((tmp_path / "gdacs.geojson").read_text())
    assert data["features"] == []


def test_broken_xml_is_reported(tmp_path):
    status = gdacs.build(
        tmp_path, Feed("<rss><channel>"), NOW, gdacs.RegionLocator(BOUNDARIES)
    )
    assert status["ok"] is False


def test_polygon_holes_are_outside():
    ring = square(0, 0, 4, 4)[0]
    hole = square(1, 1, 2, 2)[0]
    loc = gdacs.RegionLocator(
        {
            "features": [
                {
                    "properties": {"id": "H", "cc": "HH"},
                    "geometry": {"type": "Polygon", "coordinates": [ring, hole]},
                }
            ]
        }
    )
    assert loc.locate(3, 3)["id"] == "H"
    assert loc.locate(1.5, 1.5) is None


def test_build_writes_gdacs_status(tmp_path):
    from test_fetcher import run

    status, _, web = run(tmp_path, {gdacs.FEED_URL: SAMPLE})
    assert status["gdacs"]["requests"] == 1
    assert (tmp_path / "data" / "gdacs.geojson").is_file()
