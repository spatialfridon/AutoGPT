"""IDMC displacement events from HDX: last 180 days, recommended figures, joined."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cap_alerts import idmc
from cap_alerts.gdacs import RegionLocator

SAMPLE = (
    Path(__file__).parent / "samples" / "idmc" / "tst_idmc_idu_events.csv"
).read_text()
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
CSV_URL = (
    "https://data.humdata.org/dataset/x/resource/y/download/tst_idmc_idu_events.csv"
)
CLOSED_URL = "https://data.humdata.org/dataset/z/resource/w/download/closed.csv"


def square(x0, y0, x1, y1):
    return [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]


LOCATOR = RegionLocator(
    {
        "features": [
            {
                "properties": {"id": "TS-A", "cc": "TS"},
                "geometry": {"type": "Polygon", "coordinates": square(0, 0, 1, 1)},
            },
            {
                "properties": {"id": "TS-B", "cc": "TS"},
                "geometry": {"type": "Polygon", "coordinates": square(0, 1, 1, 2)},
            },
        ]
    }
)
PCODES = {"regions": {"TS-A": {"pcode": "TS01"}}}
SEARCH_RESULT = {
    "result": {
        "results": [
            {
                "name": "tst-idmc-idu-events",
                "title": "Testland - Internal Displacements Updates (IDU)",
                "license_id": "cc-by-igo",
                "license_title": "CC BY-IGO",
                "resources": [{"format": "CSV", "url": CSV_URL}],
            },
            {
                "name": "closed-idmc-idu-events",
                "title": "Closed - Internal Displacements Updates (IDU)",
                "license_id": "hdx-other",
                "resources": [{"format": "CSV", "url": CLOSED_URL}],
            },
            {"name": "no-csv-idmc-idu-events", "title": "No CSV", "resources": []},
        ]
    }
}


class FakeHdx:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def __call__(self, url, params):
        self.calls.append(url)
        if url == idmc.SEARCH:
            return json.dumps(SEARCH_RESULT)
        if self.fail:
            raise idmc.SourceError(f"HTTP 429 from {url}")
        return {CSV_URL: SAMPLE}[url]


@pytest.fixture
def result(tmp_path):
    fake = FakeHdx()
    out = tmp_path / "idmc.json"
    summary = idmc.build_idmc(
        out, get=fake, now=NOW, locator=LOCATOR, pcodes=PCODES, sleep=lambda s: None
    )
    return summary, json.loads(out.read_text()), fake


def by_id(data):
    return {f["properties"]["id"]: f["properties"] for f in data["features"]}


def test_keeps_recommended_figures_of_the_last_180_days(result):
    # 9003 is a triangulation figure, 9004 is older than 180 days, 9006 has no number.
    assert sorted(by_id(result[1])) == ["9001", "9002", "9005"]


def test_record_keeps_figure_cause_location_source_label_and_data_date(result):
    rec = by_id(result[1])["9001"]
    assert rec["figure"] == 120
    assert rec["cause"] == "conflict_violence"
    assert rec["locations"] == "Village A, Testland"
    assert rec["source"] == "IDMC"
    assert rec["label"] == "preliminary estimate"
    assert rec["data_date"] == "2026-12-16"
    assert rec["displacement_date"] == "2026-12-15"
    assert rec["licence"] == "CC BY-IGO"
    assert "description" not in rec


def test_causes_are_mapped(result):
    events = by_id(result[1])
    assert events["9002"]["cause"] == "disaster"
    assert events["9005"]["cause"] == "development"
    assert idmc.cause("Something new") == "other"


def test_events_are_joined_to_regions_by_point(result):
    events = by_id(result[1])
    assert events["9001"]["region_id"] == "TS-A"
    assert events["9001"]["pcode"] == "TS01"
    assert events["9002"]["region_id"] == "TS-B"
    assert events["9005"]["region_id"] is None


def test_summary_counts(result):
    summary = result[0]
    assert summary["records"] == 3
    assert summary["joined"] == 2
    assert summary["share_joined"] == 0.667
    assert summary["countries"] == 1
    assert summary["by_cause"] == {
        "disaster": 1,
        "conflict_violence": 1,
        "development": 1,
        "other": 0,
    }
    assert summary["datasets_skipped_for_licence"] == [
        "Closed - Internal Displacements Updates (IDU)"
    ]
    assert summary["requests"] == 2  # one search, one open CSV


def test_closed_licence_is_never_downloaded(result):
    assert CLOSED_URL not in result[2].calls


def test_failed_download_is_listed(tmp_path):
    summary = idmc.build_idmc(
        tmp_path / "i.json",
        get=FakeHdx(fail=True),
        now=NOW,
        locator=LOCATOR,
        pcodes=PCODES,
        sleep=lambda s: None,
    )
    assert summary["records"] == 0
    assert "HTTP 429" in summary["datasets_failed"][0]


def test_http_text_retries_busy_answers(monkeypatch):
    answers = [202, 429, 200]
    waits = []

    class Resp:
        def __init__(self, code):
            self.status_code = code
            self.encoding = "utf-8"
            self.text = "ok"

    class Session:
        headers = {}

        def get(self, url, params, timeout):
            return Resp(answers.pop(0))

    monkeypatch.setattr(idmc.requests, "Session", Session)
    assert idmc.http_text(sleep=waits.append)("https://x.test/a.csv", {}) == "ok"
    assert waits == list(idmc.RETRY_WAITS)


def test_http_text_gives_up_on_a_client_error(monkeypatch):
    class Resp:
        status_code = 404

    class Session:
        headers = {}

        def get(self, url, params, timeout):
            return Resp()

    monkeypatch.setattr(idmc.requests, "Session", Session)
    with pytest.raises(idmc.SourceError):
        idmc.http_text(sleep=lambda s: None)("https://x.test/a.csv", {})


def test_status_block(result, tmp_path):
    out = tmp_path / "idmc.json"
    block = idmc.status_block(out)
    assert block["ok"] is True and block["records"] == 3
    assert idmc.status_block(tmp_path / "missing.json")["ok"] is False
    (tmp_path / "bad.json").write_text("{")
    assert idmc.status_block(tmp_path / "bad.json")["ok"] is False


def test_build_lists_idmc_in_status_json(tmp_path, result):
    import shutil

    from test_fetcher import run

    (tmp_path / "data" / "people").mkdir(parents=True)
    shutil.copy(tmp_path / "idmc.json", tmp_path / "data" / "people" / "idmc.json")
    status, _, _ = run(tmp_path, {})
    assert status["idmc"]["ok"] is True


def test_build_without_idmc_says_so(tmp_path):
    from test_fetcher import run

    status, _, _ = run(tmp_path, {})
    assert status["idmc"]["ok"] is False


def test_point_lookup_can_be_limited_to_one_country():
    assert LOCATOR.locate(0.5, 0.5, "TS")["id"] == "TS-A"
    assert LOCATOR.locate(0.5, 0.5, "XX") is None


def test_iso2_map_from_pcodes():
    pcodes = {"regions": {"TS-A": {"pcode_v2": "TST.001"}, "TS-B": {"pcode_v2": ""}}}
    assert idmc.iso2_by_iso3(pcodes) == {"TST": "TS"}
