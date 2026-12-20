"""QA tests for AGPT-67 (IDMC events), written from the acceptance criteria."""

import json
import logging
from datetime import date, datetime, timezone
from pathlib import Path

from cap_alerts import idmc
from cap_alerts.gdacs import RegionLocator

ROOT = Path(__file__).parent.parent
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
HEADER = (
    "id,country,iso3,latitude,longitude,role,displacement_type,qualifier,figure,"
    "displacement_date,displacement_start_date,displacement_end_date,event_name,"
    "locations_name,created_at\n"
)
DS = {"dataset": "D", "dataset_url": "u", "licence": "CC BY-IGO", "licence_id": "cc-by"}


def row(id_, when, iso3="TST", lat=0.5, lon=0.5, role="Recommended figure", fig="5"):
    return (
        f"{id_},T,{iso3},{lat},{lon},{role},Disaster,total,{fig},{when},,,E,L,"
        "2026-12-19T00:00:00Z\n"
    )


def square(x0, y0, x1, y1):
    return [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]


def poly(id_, cc, *box):
    return {
        "properties": {"id": id_, "cc": cc},
        "geometry": {"type": "Polygon", "coordinates": square(*box)},
    }


def search(n, licence="cc-by"):
    return json.dumps(
        {
            "result": {
                "results": [
                    {
                        "name": f"c{i}-idmc-idu-events",
                        "title": f"C{i}",
                        "license_id": licence,
                        "resources": [{"format": "CSV", "url": f"https://x/{i}.csv"}],
                    }
                    for i in range(n)
                ]
            }
        }
    )


def make_get(n, csv_for, licence="cc-by"):
    calls = []

    def get(url, params):
        calls.append(url)
        if url == idmc.SEARCH:
            return search(n, licence)
        return csv_for(url)

    get.calls = calls
    return get


def build(tmp_path, get, **kw):
    kw.setdefault("sleep", lambda s: None)
    kw.setdefault("locator", RegionLocator({"features": []}))
    kw.setdefault("pcodes", {"regions": {}})
    return idmc.build_idmc(tmp_path / "i.json", get=get, now=NOW, **kw)


def features(tmp_path):
    return json.loads((tmp_path / "i.json").read_text())["features"]


# Criterion 2: last 180 days only
def test_window_edges():
    text = HEADER + row(1, "2026-06-23") + row(2, "2026-06-22")
    text += row(3, "2026-12-20") + row(4, "2026-12-21")  # 4 is in the future
    got = idmc.parse_csv(text, date(2026, 12, 20), DS)
    assert [f["properties"]["id"] for f in got] == ["1", "3"]


def test_empty_and_header_only_csv():
    assert idmc.parse_csv("", date(2026, 12, 20), DS) == []
    assert idmc.parse_csv(HEADER, date(2026, 12, 20), DS) == []


def test_bad_coordinates_and_dates_are_skipped():
    text = HEADER + row(1, "2026-12-01", lat="x") + row(2, "not-a-date") + row(3, "")
    assert idmc.parse_csv(text, date(2026, 12, 20), DS) == []


def test_same_id_in_two_country_files_kept_once(tmp_path):
    get = make_get(2, lambda u: HEADER + row(7, "2026-12-01"))
    assert build(tmp_path, get)["records"] == 1


# Criterion 3: source, data date, label on every record
def test_every_record_has_source_label_and_data_date(tmp_path):
    get = make_get(1, lambda u: HEADER + row(1, "2026-12-01") + row(2, "2026-12-02"))
    build(tmp_path, get)
    recs = features(tmp_path)
    assert len(recs) == 2
    for f in recs:
        p = f["properties"]
        assert p["source"] == "IDMC"
        assert p["label"] == "preliminary estimate"
        assert p["data_date"] == "2026-12-19"
        assert p["licence"] and p["dataset_url"]


# Criterion 4: join within the event's own country
def test_join_searches_only_the_events_country(tmp_path):
    # Two overlapping boxes of different countries: the ISO3 decides.
    loc = RegionLocator(
        {"features": [poly("AA-1", "AA", 0, 0, 1, 1), poly("BB-1", "BB", 0, 0, 1, 1)]}
    )
    pcodes = {
        "regions": {
            "AA-1": {"pcode_v2": "AAA.1", "pcode": "A1"},
            "BB-1": {"pcode_v2": "BBB.1", "pcode": "B1"},
        }
    }
    get = make_get(1, lambda u: HEADER + row(1, "2026-12-01", iso3="BBB"))
    build(tmp_path, get, locator=loc, pcodes=pcodes)
    p = features(tmp_path)[0]["properties"]
    assert (p["region_id"], p["country_code"], p["pcode"]) == ("BB-1", "BB", "B1")


def test_point_in_other_country_is_not_joined(tmp_path):
    loc = RegionLocator({"features": [poly("AA-1", "AA", 0, 0, 1, 1)]})
    pcodes = {"regions": {"AA-1": {"pcode_v2": "AAA.1"}, "BB-9": {"pcode_v2": "BBB.9"}}}
    get = make_get(1, lambda u: HEADER + row(1, "2026-12-01", iso3="BBB"))
    s = build(tmp_path, get, locator=loc, pcodes=pcodes)
    assert s["joined"] == 0 and s["share_joined"] == 0.0
    assert features(tmp_path)[0]["properties"]["region_id"] is None


def test_unknown_iso3_logs_and_falls_back_to_all_countries(tmp_path, caplog):
    loc = RegionLocator({"features": [poly("AA-1", "AA", 0, 0, 1, 1)]})
    pcodes = {"regions": {"AA-1": {"pcode_v2": "AAA.1"}}}
    get = make_get(1, lambda u: HEADER + row(1, "2026-12-01", iso3="ZZZ"))
    with caplog.at_level(logging.WARNING):
        s = build(tmp_path, get, locator=loc, pcodes=pcodes)
    assert "no ISO2 code for 'ZZZ'" in caplog.text
    assert s["joined"] == 1


def test_share_joined_is_zero_without_records(tmp_path):
    s = build(tmp_path, make_get(0, lambda u: ""))
    assert s["records"] == 0 and s["share_joined"] == 0.0 and s["data_date"] == ""


# Criterion 5: status.json
def test_status_block_rejects_non_dict_summary(tmp_path):
    (tmp_path / "a.json").write_text('{"summary": 3}')
    assert idmc.status_block(tmp_path / "a.json")["ok"] is False


# Pacing and stop rules
def test_pause_between_downloads_is_five_seconds(tmp_path):
    waits = []
    build(tmp_path, make_get(3, lambda u: HEADER), sleep=waits.append)
    assert waits == [5.0] * 4  # after the search and after each of 3 files


def test_stops_after_five_failures_in_a_row(tmp_path):
    def boom(url):
        raise idmc.SourceError("HTTP 429")

    get = make_get(9, boom)
    s = build(tmp_path, get)
    assert len(s["datasets_failed"]) == 5
    assert len(s["datasets_not_fetched"]) == 4
    assert "5 downloads failed in a row" in s["stopped_early"]
    assert len(get.calls) == 6  # search + 5


def test_a_success_resets_the_failure_count(tmp_path):
    n = {"i": 0}

    def alt(url):
        n["i"] += 1
        if n["i"] % 5:
            raise idmc.SourceError("HTTP 500")
        return HEADER + row(n["i"], "2026-12-01")

    s = build(tmp_path, make_get(10, alt))
    assert s["stopped_early"] == "" and len(s["datasets_failed"]) == 8


def test_stops_when_time_budget_is_spent(tmp_path):
    t = {"now": 0.0}

    def slow(url):
        t["now"] += 600
        return HEADER + row(url[-5], "2026-12-01")

    get = make_get(10, slow)
    s = build(tmp_path, get, clock=lambda: t["now"], budget=1500)
    assert len(get.calls) == 1 + 3  # clock at 0, 600, 1200 is under 1500; 1800 is not
    assert len(s["datasets_not_fetched"]) == 7
    assert "time budget" in s["stopped_early"]
    assert s["records"] == 3  # what was fetched is still written
    assert len(features(tmp_path)) == 3


def test_closed_licence_is_skipped_and_not_downloaded(tmp_path):
    get = make_get(2, lambda u: HEADER, licence="hdx-other")
    s = build(tmp_path, get)
    assert len(s["datasets_skipped_for_licence"]) == 2
    assert s["requests"] == 1 and get.calls == [idmc.SEARCH]


# CLI
def test_main_returns_1_when_search_fails(tmp_path, monkeypatch):
    def bad(*a, **k):
        raise idmc.SourceError("down")

    monkeypatch.setattr(idmc, "http_text", lambda: bad)
    assert idmc.main(["--out", str(tmp_path / "o.json")]) == 1
    assert not (tmp_path / "o.json").exists()


# Workflow and docs
def test_weekly_workflow_runs_idmc_without_losing_people_files():
    text = (ROOT / ".github/workflows/people-data.yml").read_text()
    assert "python -m cap_alerts.idmc --out people/idmc.json" in text
    step = text.split("Fetch IDMC")[1].split("- name:")[0]
    assert "continue-on-error: true" in step
    assert "timeout-minutes: 50" in text


def test_data_sources_doc_records_idmc_terms_and_hdx_signals():
    text = (ROOT / "docs/research/data-sources.md").read_text()
    assert "IDMC" in text and "HDX Signals" in text
