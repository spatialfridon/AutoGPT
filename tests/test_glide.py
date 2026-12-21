"""GLIDE register: recent disasters by country, without reserved fields."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cap_alerts import glide

SAMPLE = (Path(__file__).parent / "samples" / "glide" / "glideset.json").read_text()
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
ISO2 = {"TST": "TS"}


class Api:
    def __init__(self, body=SAMPLE):
        self.body = body
        self.calls = []

    def __call__(self, url, params):
        self.calls.append((url, dict(params)))
        if isinstance(self.body, Exception):
            raise self.body
        return self.body


@pytest.fixture
def result(tmp_path):
    api = Api()
    out = tmp_path / "glide.json"
    summary = glide.build_glide(out, get=api, now=NOW, iso2_of=ISO2)
    return summary, json.loads(out.read_text()), api


def test_one_request_for_the_last_90_days(result):
    _, _, api = result
    assert len(api.calls) == 1
    url, params = api.calls[0]
    assert url == glide.API
    assert (params["fromyear"], params["frommonth"], params["fromday"]) == (2026, 9, 21)
    assert (params["toyear"], params["tomonth"], params["today"]) == (2026, 12, 20)


def test_keeps_recent_records_once(result):
    records = result[1]["records"]
    assert [r["glide"] for r in records] == ["EQ-2026-000221-TST", "FL-2026-000180-XXX"]


def test_reserved_fields_and_comments_are_never_written(result, tmp_path):
    text = (tmp_path / "glide.json").read_text()
    for field in glide.RESERVED | {"comments"}:
        assert f'"{field}"' not in text
    assert "News text" not in text


def test_record_keeps_number_type_country_date_links_source_and_data_date(result):
    eq = result[1]["records"][0]
    assert eq["event"] == "EQ" and eq["event_name"] == "Earthquake"
    assert eq["iso3"] == "TST" and eq["country_code"] == "TS"
    assert eq["event_date"] == "2026-12-19"
    assert eq["url"] == (
        "https://www.glidenumber.net/glide/public/search/details.jsp?glide=23975"
    )
    assert eq["reliefweb_url"] == "https://reliefweb.int/disaster/eq-2026-000221-tst"
    assert eq["source"] == "GLIDE"
    assert eq["data_date"] == "2026-12-19"
    assert eq["magnitude"] == "5.8"


def test_glide_number_is_built_when_missing(result):
    fl = result[1]["records"][1]
    assert fl["glide"] == "FL-2026-000180-XXX"
    assert fl["country_code"] is None


def test_summary_share_joined(result):
    summary = result[0]
    assert summary["records"] == 2
    assert summary["joined"] == 1
    assert summary["share_joined"] == 0.5
    assert summary["requests"] == 1
    assert summary["data_date"] == "2026-12-19"


def test_failed_call_raises_source_error(tmp_path):
    with pytest.raises(glide.SourceError):
        glide.build_glide(
            tmp_path / "g.json",
            get=Api(glide.SourceError("HTTP 500")),
            now=NOW,
            iso2_of=ISO2,
        )


def test_status_block(result, tmp_path):
    assert glide.status_block(tmp_path / "glide.json")["ok"] is True
    assert glide.status_block(tmp_path / "none.json")["ok"] is False
    (tmp_path / "bad.json").write_text("[]")
    assert glide.status_block(tmp_path / "bad.json")["ok"] is False


def test_iso2_map_comes_from_the_pcode_file():
    assert glide.iso2_by_iso3().get("AFG") == "AF"


def test_build_lists_glide_in_status_json(tmp_path):
    from test_fetcher import run

    status, _, _ = run(tmp_path, {})
    assert status["glide"]["ok"] is False
