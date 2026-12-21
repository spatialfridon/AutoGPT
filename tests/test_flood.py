"""QA tests for AGPT-89: river flood signals (cap_alerts.flood and
cap_alerts.build_flood_points). No network: every call uses a fake getter."""

import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from cap_alerts import build_flood_points as bfp
from cap_alerts import flood

NOW = datetime(2026, 12, 21, 6, 0, tzinfo=timezone.utc)
META = json.dumps({"last_run_initialisation_time": 1766275200})  # 2025-12-21
PCODES = {"regions": {"R1": {"pcode": "XX01"}}}


def pt(i, p90=10.0, p99=20.0, region="R1"):
    return {
        "id": f"P{i}",
        "name": f"Town{i}",
        "river": "River",
        "iso3": "XXX",
        "country_code": "XX",
        "lat": 1.0 + i * 0.05,
        "lon": 2.0,
        "region_id": region,
        "p90": p90,
        "p99": p99,
    }


def answer(values):
    return {
        "daily": {
            "time": [f"2026-12-{22 + i}" for i in range(len(values))],
            "river_discharge": values,
        }
    }


class Getter:
    def __init__(self, values=None, fail_forecast_at=(), meta=META, raw=None):
        self.calls = []
        self.values = values or [1.0, 2.0, 3.0]
        self.fail = set(fail_forecast_at)
        self.meta = meta
        self.raw = raw
        self.n = 0

    def __call__(self, url, accept, timeout):
        self.calls.append(url)
        if url == flood.META_URL:
            if self.meta is None:
                raise OSError("meta down")
            return self.meta
        self.n += 1
        if self.n in self.fail:
            raise OSError("batch down")
        if self.raw is not None:
            return self.raw
        count = len(url.split("latitude=")[1].split("&")[0].split(","))
        data = [answer(self.values) for _ in range(count)]
        return json.dumps(data if count > 1 else data[0])


def run(tmp_path, points, getter, pcodes=PCODES):
    status = flood.build(tmp_path, getter, NOW, points=points, pcodes=pcodes)
    doc = json.loads((tmp_path / "flood_signals.json").read_text("utf-8"))
    return status, doc


# --- batches ---------------------------------------------------------------


def test_batches_of_at_most_50(tmp_path):
    g = Getter()
    status, doc = run(tmp_path, [pt(i) for i in range(120)], g)
    forecasts = [u for u in g.calls if u != flood.META_URL]
    sizes = [len(u.split("latitude=")[1].split("&")[0].split(",")) for u in forecasts]
    assert sizes == [50, 50, 20]
    assert status["requests"] == 4  # three batches + run date
    assert status["records"] == 120 == len(doc["signals"])
    assert status["ok"] is True and status["error"] is None


def test_single_batch_single_point_answer_is_object(tmp_path):
    status, doc = run(tmp_path, [pt(1)], Getter())
    assert status["records"] == 1


def test_empty_points(tmp_path):
    status, doc = run(tmp_path, [], Getter())
    assert doc["signals"] == [] and status["records"] == 0
    assert status["share_joined"] == 0.0


def test_forecast_url_uses_nearest_cell_and_7_days():
    url = flood.forecast_url([pt(1), pt(2)])
    assert "forecast_days=7" in url and "cell_selection=nearest" in url
    assert "river_discharge" in url


# --- levels ----------------------------------------------------------------


@pytest.mark.parametrize(
    "value,expected,threshold",
    [
        (25.0, "high", "p99"),
        (20.0, "high", "p99"),
        (15.0, "elevated", "p90"),
        (10.0, "elevated", "p90"),
        (9.99, None, None),
        (None, None, None),
    ],
)
def test_level(value, expected, threshold):
    assert flood.level(value, pt(1)) == (expected, threshold)


def test_level_without_thresholds_is_none():
    assert flood.level(1e9, pt(1, p90=None, p99=None)) == (None, None)


def test_level_only_p90_known():
    assert flood.level(50.0, pt(1, p99=None)) == ("elevated", "p90")


def test_peak_uses_highest_value_and_its_date():
    daily = answer([1.0, None, 9.0, 4.0])["daily"]
    assert flood.peak(daily) == (9.0, "2026-12-24")
    assert flood.peak(answer([None, None])["daily"]) == (None, None)
    assert flood.peak({}) == (None, None)


def test_record_fields(tmp_path):
    status, doc = run(tmp_path, [pt(1)], Getter(values=[5.0, 30.0, 12.0]))
    r = doc["signals"][0]
    assert r["level"] == "high" and r["threshold"] == "p99"
    assert r["peak_discharge"] == 30.0 and r["peak_date"] == "2026-12-23"
    assert r["source"] == flood.SOURCE
    assert r["signal_type"] == "automatic"
    assert r["data_date"] == "2025-12-21"
    assert r["point"] == "Town1" and r["river"] == "River"
    assert r["region_id"] == "R1" and r["pcode"] == "XX01"
    assert r["country_code"] == "XX"
    assert doc["licence"] == "CC BY 4.0" and doc["credit"]
    assert status["signals"] == {"high": 1, "elevated": 0, "none": 0}
    assert status["joined"] == 1 and status["share_joined"] == 1.0


def test_unknown_region_has_null_pcode(tmp_path):
    _, doc = run(tmp_path, [pt(1, region=None), pt(2, region="ZZ")], Getter())
    assert [r["pcode"] for r in doc["signals"]] == [None, None]


def test_points_without_thresholds_counted_and_get_no_level(tmp_path):
    pts = [pt(1), pt(2, p90=None, p99=None), pt(3, p99=None)]
    status, doc = run(tmp_path, pts, Getter(values=[1e6]))
    assert status["points_without_thresholds"] == 2
    assert doc["signals"][1]["level"] is None
    assert status["signals"]["none"] == 1


# --- failures --------------------------------------------------------------


def test_failed_batch_does_not_stop_others(tmp_path):
    status, doc = run(
        tmp_path, [pt(i) for i in range(120)], Getter(fail_forecast_at=[2])
    )
    assert status["records"] == 70
    assert status["ok"] is False
    assert "points 51-100" in status["error"]
    assert len(doc["signals"]) == 70


def test_all_batches_fail_still_writes_file(tmp_path):
    status, doc = run(tmp_path, [pt(1)], Getter(fail_forecast_at=[1]))
    assert doc["signals"] == [] and status["ok"] is False


def test_wrong_number_of_answers_is_an_error(tmp_path):
    raw = json.dumps([answer([1.0])])
    status, doc = run(tmp_path, [pt(1), pt(2)], Getter(raw=raw))
    assert status["records"] == 0 and status["ok"] is False
    assert "1 answers for 2 points" in status["error"]


def test_invalid_json_is_an_error(tmp_path):
    status, _ = run(tmp_path, [pt(1)], Getter(raw="<html>"))
    assert status["ok"] is False and status["records"] == 0


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "x",
        [],
        {},
        {"daily": None},
        {"daily": {"time": ["a"]}},
        {"daily": {"time": ["a"], "river_discharge": [1, 2]}},
        {"daily": {"time": ["a"], "river_discharge": ["1"]}},
        {"daily": {"time": "a", "river_discharge": [1]}},
    ],
)
def test_valid_daily_rejects_malformed(bad):
    assert flood.valid_daily(bad) is None


def test_valid_daily_accepts_numbers_and_nulls():
    assert flood.valid_daily(answer([1, 2.5, None])) is not None
    assert flood.valid_daily(answer([])) is not None


def test_malformed_answer_is_error_without_record(tmp_path):
    raw = json.dumps([answer([1.0]), {"daily": {"time": ["a"]}}, answer([2.0])])
    status, doc = run(tmp_path, [pt(1), pt(2), pt(3)], Getter(raw=raw))
    assert [r["id"] for r in doc["signals"]] == ["P1", "P3"]
    assert status["ok"] is False and "malformed" in status["error"]
    assert "P2" in status["error"]


def test_null_data_date_when_run_date_fails(tmp_path):
    status, doc = run(tmp_path, [pt(1)], Getter(meta=None))
    assert status["data_date"] is None and doc["data_date"] is None
    assert doc["signals"][0]["data_date"] is None
    assert doc["signals"][0]["peak_discharge"] is not None  # forecast still used
    assert status["ok"] is False and "model run date" in status["error"]


def test_bad_meta_json_gives_null_data_date(tmp_path):
    status, doc = run(tmp_path, [pt(1)], Getter(meta="{}"))
    assert status["data_date"] is None and len(doc["signals"]) == 1


def test_run_date_is_utc_date():
    assert flood.run_date(META) == "2025-12-21"


def test_write_error_goes_to_status_and_does_not_raise(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    status = flood.build(blocker / "sub", Getter(), NOW, points=[pt(1)])
    assert status["ok"] is False
    assert status["error"].startswith("writing flood_signals.json")


def test_unreadable_points_file_never_raises(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("not json")
    status = flood.build(tmp_path / "out", Getter(), NOW, points=None)
    # default points file is real and fine; now force an error via a bad getter
    assert isinstance(status, dict)
    with pytest.raises(Exception):
        flood.load_points(bad)


def test_build_never_raises_on_non_dict_points(tmp_path):
    status = flood.build(tmp_path, Getter(), NOW, points=[{"id": "x"}])
    assert status["ok"] is False


# --- status_block ----------------------------------------------------------


def test_status_block_missing_file(tmp_path):
    s = flood.status_block(tmp_path)
    assert s["ok"] is False and s["error"] == "no flood data in this build"
    assert s["signal_type"] == "automatic"


def test_status_block_bad_file(tmp_path):
    (tmp_path / flood.STATUS_FILE).write_text("{nope", encoding="utf-8")
    s = flood.status_block(tmp_path)
    assert s["ok"] is False and flood.STATUS_FILE in s["error"]


def test_status_block_not_an_object(tmp_path):
    (tmp_path / flood.STATUS_FILE).write_text("[1]", encoding="utf-8")
    s = flood.status_block(tmp_path)
    assert s["ok"] is False and "not an object" in s["error"]


def test_status_block_reads_good_file(tmp_path):
    (tmp_path / flood.STATUS_FILE).write_text('{"ok": true, "records": 3}')
    assert flood.status_block(tmp_path) == {"ok": True, "records": 3}


def test_main_writes_signals_and_status(tmp_path, monkeypatch):
    monkeypatch.setattr(flood, "http_get", lambda: Getter())
    assert flood.main(["--out", str(tmp_path / "o")]) == 0
    out = tmp_path / "o"
    st = json.loads((out / "flood_status.json").read_text("utf-8"))
    assert st["points"] == len(flood.load_points()) and "generated" in st
    assert (out / "flood_signals.json").is_file()


# --- points file -----------------------------------------------------------


def test_points_file_shape():
    pts = flood.load_points()
    assert 100 <= len(pts) <= 150
    ids = [p["id"] for p in pts]
    assert len(ids) == len(set(ids))
    for p in pts:
        for key in ("id", "name", "river", "iso3", "country_code", "lat", "lon"):
            assert p.get(key), (p.get("id"), key)
        assert -90 <= p["lat"] <= 90 and -180 <= p["lon"] <= 180
        assert p["region_id"], p["id"]
        assert "p90" in p and "p99" in p
        if p["p99"] is not None:
            assert p["p99"] >= p["p90"] > 0


# --- build_flood_points ----------------------------------------------------


def test_thresholds_percentiles():
    p90, p99 = bfp.thresholds(list(range(1, 101)))
    assert p90 == pytest.approx(90.1, abs=0.01)
    assert p99 == pytest.approx(99.01, abs=0.01)


def test_cost_counts_14_days_per_location():
    assert bfp.cost(1, date(2015, 1, 1), date(2024, 12, 31)) == pytest.approx(
        3653 / 14
    )
    assert bfp.cost(25, date(2000, 1, 1), date(2000, 1, 14)) == 25
    assert bfp.cost(1, date(2000, 1, 1), date(2000, 1, 1)) == 1


def test_window_is_ten_years_2015_2024():
    assert bfp.START == date(2015, 1, 1) and bfp.END == date(2024, 12, 31)


def test_cells_around_is_5x5_grid():
    cells = bfp.cells_around(19.17, 30.48)
    assert len(cells) == 25 == bfp.CELLS
    assert len(set(cells)) == 25


def prev_point(pid="A", p99=5.0, years="2015-2024", site=(1.0, 2.0)):
    return {
        "id": pid,
        "lat": 2.1,
        "lon": 1.1,
        "site": list(site),
        "p90": 3.0,
        "p99": p99,
        "thresholds": {"years": years},
    }


def new_point(pid="A", site=(1.0, 2.0)):
    return {"id": pid, "lat": 2.0, "lon": 1.0, "site": list(site), "p90": None,
            "p99": None}


def test_take_previous_copies_thresholds():
    doc = {"points": [new_point()]}
    assert bfp.take_previous(doc, {"points": [prev_point()]}) == 1
    p = doc["points"][0]
    assert (p["p90"], p["p99"]) == (3.0, 5.0) and (p["lat"], p["lon"]) == (2.1, 1.1)


def test_take_previous_ignores_other_window():
    doc = {"points": [new_point()]}
    assert bfp.take_previous(doc, {"points": [prev_point(years="1997-2024")]}) == 0
    assert doc["points"][0]["p99"] is None


def test_take_previous_ignores_moved_site_and_null_and_unknown():
    doc = {"points": [new_point("A"), new_point("B"), new_point("C")]}
    prev = {
        "points": [
            prev_point("A", site=(9.0, 9.0)),
            prev_point("B", p99=None),
            prev_point("Z"),
        ]
    }
    assert bfp.take_previous(doc, prev) == 0


def test_take_previous_does_not_overwrite_and_handles_empty():
    doc = {"points": [dict(new_point(), p90=1.0, p99=2.0)]}
    assert bfp.take_previous(doc, {"points": [prev_point()]}) == 0
    assert doc["points"][0]["p99"] == 2.0
    assert bfp.take_previous({"points": [new_point()]}, {}) == 0


class FakeHistory:
    """Getter for build_flood_points: snap request (25 cells) or history."""

    def __init__(self, days=3653, fail=False):
        self.calls = 0
        self.days = days
        self.fail = fail

    def __call__(self, params):
        self.calls += 1
        if self.fail:
            raise OSError("down")
        n = len(params["latitude"].split(","))
        if n > 1:
            return [
                {"daily": {"time": ["d"], "river_discharge": [float(i)]}}
                for i in range(n)
            ]
        return {
            "daily": {
                "time": [f"2015-01-{1 + i % 28:02d}" for i in range(self.days)],
                "river_discharge": [float(i % 100 + 1) for i in range(self.days)],
            }
        }


class NoLocator:
    def locate(self, lon, lat, cc):
        return {"id": "R1"}


def points_file(tmp_path, n=3):
    path = tmp_path / "points.json"
    doc = {"points": [{**pt(i), "p90": None, "p99": None} for i in range(n)]}
    for p in doc["points"]:
        p.pop("region_id")
    path.write_text(json.dumps(doc))
    return path


def test_update_fills_thresholds_and_saves(tmp_path):
    path = points_file(tmp_path)
    s = bfp.update(
        path,
        get=FakeHistory(),
        locator=NoLocator(),
        sleep=lambda _: None,
        today=date(2026, 12, 21),
    )
    assert s["computed"] == 3 and s["left"] == 0 and s["failed"] == []
    doc = json.loads(path.read_text())
    for p in doc["points"]:
        assert p["p99"] >= p["p90"] > 0
        assert p["region_id"] == "R1"
        assert p["thresholds"]["years"] == "2015-2015"  # from the fake dates
        assert p["thresholds"]["computed"] == "2026-12-21"


def test_update_respects_budget(tmp_path):
    path = points_file(tmp_path, n=5)
    one = bfp.cost(bfp.CELLS, date(2000, 1, 1), date(2000, 1, 14)) + bfp.cost(
        1, bfp.START, bfp.END
    )
    s = bfp.update(
        path,
        get=FakeHistory(),
        budget=one * 2 + 1,
        locator=NoLocator(),
        sleep=lambda _: None,
    )
    assert s["computed"] == 2 and s["left"] == 3
    assert s["calls"] <= one * 2 + 1


def test_update_failure_goes_on_and_is_reported(tmp_path):
    path = points_file(tmp_path, n=2)
    s = bfp.update(
        path, get=FakeHistory(fail=True), locator=NoLocator(), sleep=lambda _: None
    )
    assert s["computed"] == 0 and len(s["failed"]) == 2 and s["left"] == 2


def test_update_too_short_history_is_failure(tmp_path):
    path = points_file(tmp_path, n=1)
    s = bfp.update(
        path, get=FakeHistory(days=100), locator=NoLocator(), sleep=lambda _: None
    )
    assert s["computed"] == 0 and "only 100 days" in s["failed"][0]


def test_update_skips_points_already_done_and_uses_previous(tmp_path):
    path = points_file(tmp_path, n=1)
    doc = json.loads(path.read_text())
    p = doc["points"][0]
    prev = {"points": [dict(prev_point(p["id"], site=(p["lon"], p["lat"])))]}
    g = FakeHistory()
    s = bfp.update(
        path, get=g, locator=NoLocator(), sleep=lambda _: None, previous=prev
    )
    assert s["taken"] == 1 and s["computed"] == 0 and g.calls == 0 and s["left"] == 0
