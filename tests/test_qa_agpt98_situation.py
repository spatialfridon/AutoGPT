"""QA for AGPT-98: data/situation.json and count(). Local sample files only."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from cap_alerts import situation
from cap_alerts.situation import build, build_situation, count

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 6, 10, 12, 0, tzinfo=timezone.utc)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def hours_ago(h):
    return iso(NOW - timedelta(hours=h))


def w(path, doc):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc), encoding="utf-8")


def cap(out, alerts):
    """alerts: list of (id, event, severity, expires, region_ids)."""
    feats, areas = [], []
    for aid, event, sev, exp, rids in alerts:
        props = {
            "id": aid,
            "event": event,
            "category": "Met",
            "severity": sev,
            "expires": exp,
            "link": "http://x/" + aid,
        }
        feats.append({"properties": props})
        areas.append({"properties": {"alert_id": aid, "region_ids": rids}})
    w(out / "alerts.geojson", {"generated": iso(NOW), "features": feats})
    w(out / "areas.geojson", {"features": areas})


def usgs(out, recs):
    records = [
        {"id": "q%d" % i, "magnitude": m, "time": t, "region_id": r}
        for i, (m, t, r) in enumerate(recs)
    ]
    w(out / "earthquakes.json", {"data_date": iso(NOW), "records": records})


def hazards(doc, rid, source=None):
    hs = doc["regions"][rid]["hazards"]
    return [h for h in hs if source is None or h["source"] == source]


def people(out, iso3, rid, need=None, phases=None):
    region = {"region_ids": [rid]}
    if need is not None:
        region["people_in_need"] = {"value": need, "data_date": "2026-01-01"}
    if phases:
        region["ipc"] = {"phases": phases, "data_date": "2026-01-01"}
    w(out / "people" / (iso3 + ".json"), {"regions": [region]})


def gdacs(out, items):
    w(out / "gdacs.geojson", {"features": [{"properties": p} for p in items]})


# ---- criterion 2: rules -------------------------------------------------


def test_cap_expired_not_active_and_in_force_active(tmp_path):
    soon = iso(NOW + timedelta(hours=3))
    cap(
        tmp_path,
        [
            ("old", "Flood", "Severe", hours_ago(1), ["AA-1"]),
            ("new", "Flood", "Severe", soon, ["AA-2"]),
        ],
    )
    d = build_situation(tmp_path, NOW)
    assert hazards(d, "AA-1")[0]["active"] is False
    assert hazards(d, "AA-2")[0]["active"] is True


@pytest.mark.parametrize(
    "sev,expected",
    [("Extreme", True), ("Severe", True), ("Moderate", False), ("Minor", False)],
)
def test_cap_severity(tmp_path, sev, expected):
    cap(tmp_path, [("a", "x", sev, iso(NOW + timedelta(hours=1)), ["AA-1"])])
    assert hazards(build_situation(tmp_path, NOW), "AA-1")[0]["severe"] is expected


@pytest.mark.parametrize(
    "event,typ",
    [
        ("Flood warning", "flood"),
        ("Heavy rain", "flood"),
        ("Thunderstorm", "storm"),
        ("Tropical cyclone", "storm"),
        ("Forest fire", "fire"),
        ("Earthquake", "earthquake"),
        ("Extreme heat", "heat"),
        ("High temperature", "heat"),
        ("Frost", "cold"),
        ("Heavy snow", "cold"),
        ("Terrain advisory", "other"),
        ("Police notice", "other"),
        ("", "other"),
    ],
)
def test_cap_type(event, typ):
    assert situation.cap_type(event) == typ


@pytest.mark.parametrize(
    "level,severe", [("Green", False), ("Orange", True), ("Red", True)]
)
def test_gdacs_level_severe(tmp_path, level, severe):
    gdacs(
        tmp_path,
        [
            {
                "eventtype": "FL",
                "eventid": "1",
                "alertlevel": level,
                "region_id": "AA-1",
                "todate": hours_ago(1),
            }
        ],
    )
    h = hazards(build_situation(tmp_path, NOW), "AA-1", "gdacs")[0]
    assert h["severe"] is severe and h["type"] == "flood" and h["active"] is True


def test_gdacs_types_and_current(tmp_path):
    items = [
        {
            "eventtype": t,
            "eventid": t,
            "region_id": "AA-1",
            "alertlevel": "Green",
            "todate": hours_ago(100),
            "current": c,
        }
        for t, c in (("TC", False), ("WF", True), ("EQ", False), ("DR", False))
    ]
    gdacs(tmp_path, items)
    hs = hazards(build_situation(tmp_path, NOW), "AA-1")
    assert [h["type"] for h in hs] == ["storm", "fire", "earthquake", "other"]
    assert [h["active"] for h in hs] == [False, True, False, False]


def test_gdacs_49h_old_not_active(tmp_path):
    gdacs(
        tmp_path,
        [
            {"eventtype": "FL", "eventid": "1", "region_id": "AA-1",
             "alertlevel": "Red", "todate": hours_ago(49), "current": False},
        ],
    )
    assert hazards(build_situation(tmp_path, NOW), "AA-1")[0]["active"] is False


def test_usgs_magnitude_boundary(tmp_path):
    usgs(tmp_path, [(5.9, hours_ago(1), "AA-1"), (6.0, hours_ago(1), "AA-2")])
    d = build_situation(tmp_path, NOW)
    assert hazards(d, "AA-1")[0]["severe"] is False
    assert hazards(d, "AA-2")[0]["severe"] is True
    assert hazards(d, "AA-2")[0]["type"] == "earthquake"


def test_event_49h_old_not_active_47h_active(tmp_path):
    usgs(tmp_path, [(7.0, hours_ago(49), "AA-1"), (7.0, hours_ago(47), "AA-2")])
    d = build_situation(tmp_path, NOW)
    assert hazards(d, "AA-1")[0]["active"] is False
    assert hazards(d, "AA-2")[0]["active"] is True


def test_eonet_never_severe_and_49h_not_active(tmp_path):
    recs = [
        {"id": "a", "category": "severeStorms", "date": hours_ago(1),
         "region_id": "AA-1", "link": "l1"},
        {"id": "b", "category": "volcanoes", "date": hours_ago(49),
         "region_id": "AA-2", "link": "l2"},
    ]
    w(tmp_path / "eonet.json", {"data_date": iso(NOW), "records": recs})
    d = build_situation(tmp_path, NOW)
    a, b = hazards(d, "AA-1")[0], hazards(d, "AA-2")[0]
    assert (a["severe"], a["active"], a["type"]) == (False, True, "storm")
    assert (b["severe"], b["active"], b["type"]) == (False, False, "other")


def _flood(out, signals):
    w(out / "flood_signals.json", {"data_date": "2026-06-10", "signals": signals})


def test_flood_elevated_not_severe_high_severe(tmp_path):
    _flood(
        tmp_path,
        [
            {"id": "f1", "region_id": "AA-1", "level": "elevated",
             "peak_date": "2026-06-11"},
            {"id": "f2", "region_id": "AA-2", "level": "high",
             "peak_date": "2026-06-11"},
            {"id": "f3", "region_id": "AA-3", "level": None,
             "peak_date": "2026-06-11"},
        ],
    )
    d = build_situation(tmp_path, NOW)
    assert hazards(d, "AA-1")[0]["severe"] is False
    assert hazards(d, "AA-2")[0]["severe"] is True
    assert hazards(d, "AA-2")[0]["type"] == "flood"
    assert "AA-3" not in d["regions"]


def test_flood_active_only_within_72h(tmp_path):
    _flood(
        tmp_path,
        [
            {"id": "in", "region_id": "AA-1", "level": "high",
             "peak_date": "2026-06-13"},
            {"id": "late", "region_id": "AA-2", "level": "high",
             "peak_date": "2026-06-20"},
        ],
    )
    d = build_situation(tmp_path, NOW)
    assert hazards(d, "AA-1")[0]["active"] is True
    assert hazards(d, "AA-2")[0]["active"] is False


# ---- criterion 1: structure and status ---------------------------------


def test_structure_and_source_order(tmp_path):
    usgs(tmp_path, [(6.5, hours_ago(1), "AA-1")])
    d = build_situation(tmp_path, NOW)
    assert d["generated"] == iso(NOW)
    ids = [s["id"] for s in d["sources"]]
    assert ids[:7] == ["cap", "gdacs", "usgs", "eonet", "flood", "fires", "forecast"]
    by = {s["id"]: s for s in d["sources"]}
    for s in d["sources"]:
        for k in ("id", "name", "group", "type", "available"):
            assert k in s
    assert by["cap"]["type"] == "official"
    assert by["gdacs"]["type"] == "automatic" and by["usgs"]["type"] == "automatic"
    assert by["eonet"]["type"] == "automatic" and by["eonet"]["note"] == "unofficial"
    assert by["flood"]["type"] == "model" and by["forecast"]["type"] == "model"
    assert by["fires"]["available"] is False
    assert by["forecast"]["available"] is False
    assert all(by[i]["group"] == "hazard" for i in ids[:7])
    r = d["regions"]["AA-1"]
    for k in ("country_code", "country", "region", "people", "hazards"):
        assert k in r
    assert set(r["hazards"][0]) == {"source", "type", "severe", "active", "ref"}


def test_people_figures_shape_and_ipc3(tmp_path):
    people(tmp_path, "AAA", "AA-1", need=500, phases={"1": 9, "3": 10, "4": 5, "5": 1})
    p = build_situation(tmp_path, NOW)["regions"]["AA-1"]["people"]
    assert p["in_need"]["value"] == 500
    assert p["ipc3"]["value"] == 16
    for k in ("value", "period", "source"):
        assert k in p["ipc3"]
    assert "displaced" not in p


def test_displaced_only_last_180_days(tmp_path):
    def f(date, fig):
        props = {"region_id": "AA-1", "figure": fig, "displacement_date": date}
        return {"properties": props}

    feats = [f("2026-06-01", 100), f("2026-03-01", 50), f("2025-10-01", 999)]
    w(tmp_path / "people" / "idmc.json", {"features": feats})
    d = build_situation(tmp_path, NOW)
    assert d["regions"]["AA-1"]["people"]["displaced"]["value"] == 150


def test_build_writes_file_and_status_block(tmp_path):
    usgs(tmp_path, [(6.5, hours_ago(1), "AA-1"), (4.0, hours_ago(1), "AA-2")])
    people(tmp_path, "AAA", "AA-1", need=10)
    st = build(tmp_path, NOW)
    assert st["ok"] is True and st["error"] is None
    assert st["regions"] == 2
    assert st["regions_with_people"] == 1
    assert st["regions_with_active_severe_hazard"] == 1
    doc = json.loads((tmp_path / "situation.json").read_text(encoding="utf-8"))
    assert set(doc) >= {"generated", "sources", "regions"}


def test_fetch_build_puts_situation_in_status_json():
    src = (ROOT / "cap_alerts" / "fetch.py").read_text()
    assert 'status["situation"] = situation.build(' in src
    # runs after the other sources, before status.json is written
    assert src.index('status["situation"]') < src.index('"status.json"', src.index("def build("))


def test_data_sources_doc_mentions_file():
    doc = (ROOT / "docs" / "research" / "data-sources.md").read_text()
    assert "situation.json" in doc


# ---- criterion 3: counting once ---------------------------------------


def _two_hazard_situation(tmp_path):
    usgs(tmp_path, [(6.5, hours_ago(1), "AA-1")])
    gdacs(
        tmp_path,
        [
            {"eventtype": "FL", "eventid": "1", "alertlevel": "Red",
             "region_id": "AA-1", "current": True},
        ],
    )
    people(tmp_path, "AAA", "AA-1", need=1000)
    return build_situation(tmp_path, NOW)


def test_two_severe_hazards_count_once_total_once_per_type(tmp_path):
    d = _two_hazard_situation(tmp_path)
    c = count(d, ["usgs", "gdacs"], "in_need")
    assert c["total"] == 1000
    assert c["by_type"] == {"earthquake": 1000, "flood": 1000}
    assert c["by_country"] == {"AA": 1000}
    assert len(c["regions"]) == 1


def test_two_hazards_same_type_count_once(tmp_path):
    usgs(tmp_path, [(6.5, hours_ago(1), "AA-1"), (7.0, hours_ago(2), "AA-1")])
    people(tmp_path, "AAA", "AA-1", need=1000)
    c = count(build_situation(tmp_path, NOW), ["usgs"], "in_need")
    assert c["total"] == 1000 and c["by_type"] == {"earthquake": 1000}


def test_count_source_and_type_filter(tmp_path):
    d = _two_hazard_situation(tmp_path)
    assert count(d, ["usgs"], "in_need")["by_type"] == {"earthquake": 1000}
    assert count(d, ["cap"], "in_need")["total"] == 0
    c = count(d, ["usgs", "gdacs"], "in_need", "flood")
    assert c["by_type"] == {"flood": 1000}
    assert count(d, ["usgs", "gdacs"], "in_need", "storm")["total"] == 0


def test_count_ignores_not_severe_or_not_active():
    haz = [
        {"source": "usgs", "type": "earthquake", "severe": False, "active": True},
        {"source": "usgs", "type": "earthquake", "severe": True, "active": False},
    ]
    sit = {
        "regions": {
            "AA-1": {
                "country_code": "AA",
                "people": {"in_need": {"value": 5}},
                "hazards": haz,
            }
        }
    }
    c = count(sit, ["usgs"], "in_need")
    assert c["total"] == 0 and c["regions"] == []
    assert c["group_total"] == 5


def test_count_whole_region_figure_never_share(tmp_path):
    usgs(tmp_path, [(6.5, hours_ago(1), "AA-1")])
    people(tmp_path, "AAA", "AA-1", need=700)
    d = build_situation(tmp_path, NOW)
    d["regions"]["AA-9"] = {
        "country_code": "AA",
        "people": {"in_need": {"value": 300}},
        "hazards": [],
    }
    c = count(d, ["usgs"], "in_need")
    assert c["total"] == 700 and c["group_total"] == 1000


# ---- criterion 4: no data ----------------------------------------------


def test_region_without_figure_is_no_data_not_zero(tmp_path):
    usgs(tmp_path, [(6.5, hours_ago(1), "AA-1"), (6.5, hours_ago(1), "BB-1")])
    people(tmp_path, "AAA", "AA-1", need=40)
    c = count(build_situation(tmp_path, NOW), ["usgs"], "in_need")
    assert c["total"] == 40
    assert "BB" not in c["by_country"]
    by = {r["region_id"]: r for r in c["regions"]}
    assert by["BB-1"]["no_data"] is True and by["BB-1"]["value"] is None
    assert by["AA-1"]["no_data"] is False and by["AA-1"]["value"] == 40


def test_group_missing_means_no_data_even_if_other_group_present(tmp_path):
    usgs(tmp_path, [(6.5, hours_ago(1), "AA-1")])
    people(tmp_path, "AAA", "AA-1", need=40)
    c = count(build_situation(tmp_path, NOW), ["usgs"], "displaced")
    assert c["total"] == 0
    assert c["regions"][0]["no_data"] is True


def test_zero_figure_is_data_not_no_data(tmp_path):
    usgs(tmp_path, [(6.5, hours_ago(1), "AA-1")])
    people(tmp_path, "AAA", "AA-1", need=0)
    c = count(build_situation(tmp_path, NOW), ["usgs"], "in_need")
    assert c["regions"][0]["no_data"] is False


def test_ipc3_without_phase_3_4_5_is_no_figure(tmp_path):
    people(tmp_path, "AAA", "AA-1", phases={"1": 5, "2": 5})
    d = build_situation(tmp_path, NOW)
    assert "ipc3" not in d["regions"].get("AA-1", {}).get("people", {})


def test_count_empty_situation():
    c = count({"regions": {}}, ["cap"], "in_need")
    assert c["total"] == 0 and c["regions"] == [] and c["group_total"] == 0
    assert count({}, [], "ipc3")["total"] == 0


# ---- criterion 5: missing / broken inputs ------------------------------


def test_empty_folder_all_unavailable_no_error(tmp_path):
    st = build(tmp_path, NOW)
    assert st["ok"] is True and st["error"] is None
    assert st["regions"] == 0 and st["sources_available"] == []
    d = json.loads((tmp_path / "situation.json").read_text(encoding="utf-8"))
    assert all(s["available"] is False for s in d["sources"])
    assert len(d["sources"]) >= 7


def test_one_source_present_others_unavailable(tmp_path):
    usgs(tmp_path, [(6.5, hours_ago(1), "AA-1")])
    d = build_situation(tmp_path, NOW)
    by = {s["id"]: s["available"] for s in d["sources"]}
    assert by["usgs"] is True
    assert not any(by[k] for k in ("cap", "gdacs", "eonet", "flood", "fires"))


@pytest.mark.parametrize(
    "name", ["earthquakes.json", "gdacs.geojson", "eonet.json", "flood_signals.json"]
)
def test_corrupt_file_marks_unavailable_not_error(tmp_path, name):
    (tmp_path / name).write_text("{not json", encoding="utf-8")
    st = build(tmp_path, NOW)
    assert st["ok"] is True
    assert (tmp_path / "situation.json").exists()


def test_wrong_type_json_does_not_raise(tmp_path):
    for name in (
        "earthquakes.json",
        "gdacs.geojson",
        "eonet.json",
        "flood_signals.json",
        "alerts.geojson",
        "areas.geojson",
    ):
        (tmp_path / name).write_text("[]", encoding="utf-8")
    (tmp_path / "people").mkdir()
    (tmp_path / "people" / "idmc.json").write_text("[]", encoding="utf-8")
    (tmp_path / "people" / "AAA.json").write_text("[]", encoding="utf-8")
    assert build(tmp_path, NOW)["ok"] is True


def test_build_never_raises_when_out_dir_unwritable(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    st = build(blocker / "sub", NOW)
    assert st["ok"] is False and st["error"]


def test_missing_people_dir_marks_people_unavailable(tmp_path):
    by = {s["id"]: s["available"] for s in build_situation(tmp_path, NOW)["sources"]}
    assert by["hapi"] is False and by["idmc"] is False
