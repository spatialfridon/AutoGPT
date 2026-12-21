"""QA for AGPT-93: Google Flood Forecasting gauges (acceptance criteria 1-5)."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from cap_alerts import google_flood as gf
from cap_alerts.gdacs import RegionLocator

ROOT = Path(__file__).parent.parent
SAMPLES = Path(__file__).parent / "samples" / "google_flood"
NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
KEY = "SECRET-KEY-123"


def sample(name):
    return json.loads((SAMPLES / name).read_text())


def box(x, y):
    d = 0.2
    return [
        [[x - d, y - d], [x + d, y - d], [x + d, y + d], [x - d, y + d], [x - d, y - d]]
    ]


def region(rid, x, y):
    return {
        "properties": {"id": rid, "cc": "BD", "name": rid},
        "geometry": {"type": "Polygon", "coordinates": box(x, y)},
    }


LOCATOR = RegionLocator(
    {
        "features": [
            region("BD-F", 89.6703, 25.1712),
            region("BD-C", 89.7522, 23.6017),
            region("BD-G", 91.8611, 24.9045),
        ]
    }
)
PCODES = {
    "regions": {
        "BD-F": {"pcode": "BD55", "pcode_v2": "BGD.1_1"},
        "BD-C": {"pcode": "BD30", "pcode_v2": "BGD.2_1"},
        "BD-G": {"pcode": "BD60", "pcode_v2": "BGD.3_1"},
    }
}


def people(tmp_path, by_country=None):
    d = tmp_path / "people"
    d.mkdir(exist_ok=True)
    by_country = by_country or {"BGD": {"regions": 8}, "XXX": {"regions": 0}}
    (d / "summary.json").write_text(json.dumps({"by_country": by_country}))


class Poster:
    def __init__(self):
        self.calls = []

    def __call__(self, url, body, key):
        self.calls.append((url, dict(body), key))
        if url == gf.STATUS_URL:
            return sample("flood_status_BD.json")
        if body.get("pageToken"):
            return sample("gauges_BD_page2.json")
        return sample("gauges_BD_page1.json")


def build(tmp_path, post, **kw):
    kw.setdefault("key", KEY)
    return gf.build(tmp_path, NOW, post=post, locator=LOCATOR, pcodes=PCODES, **kw)


def run(tmp_path, post=None, **kw):
    people(tmp_path)
    post = post or Poster()
    st = build(tmp_path, post, **kw)
    f = tmp_path / "google_flood.json"
    doc = json.loads(f.read_text()) if f.exists() else None
    return st, doc, post


def by_id(doc):
    return {r["id"]: r for r in doc["records"]}


# AC1
def test_ac1_terms_recorded_in_data_sources():
    text = (ROOT / "docs/research/data-sources.md").read_text()
    assert "Google Flood Forecasting" in text
    assert "CC BY 4.0" in text
    assert "Google Flood Hub" in text


# AC2
def test_ac2_requests_only_countries_with_people_data_in_iso2(tmp_path):
    _, _, post = run(tmp_path)
    assert post.calls
    assert {c[1]["regionCode"] for c in post.calls} == {"BD"}


def test_ac2_batched_pages_and_request_count(tmp_path):
    st, _, post = run(tmp_path)
    urls = [c[0] for c in post.calls]
    assert urls.count(gf.GAUGES_URL) == 2  # two pages, followed by token
    assert urls.count(gf.STATUS_URL) == 1
    assert st["requests"] == 3
    assert all(c[1]["pageSize"] == gf.PAGE_SIZE for c in post.calls)


def test_ac2_request_cap_is_respected(tmp_path):
    st, _, post = run(tmp_path, max_requests=2)
    assert len(post.calls) <= 2
    assert st["requests"] <= 2


def test_ac2_cap_lists_skipped_countries_and_marks_truncated(tmp_path):
    people(tmp_path, {"BGD": {"regions": 8}, "NPL": {"regions": 5}})
    pcodes = {
        "regions": {
            **PCODES["regions"],
            "NP-1": {"pcode": "NP1", "pcode_v2": "NPL.1_1"},
        }
    }
    post = Poster()
    st = gf.build(
        tmp_path,
        NOW,
        key=KEY,
        post=post,
        locator=LOCATOR,
        pcodes=pcodes,
        max_requests=3,
    )
    assert st["requests"] == 3
    assert st["truncated"] is True
    assert st["countries_requested"] == 1
    assert len(st["skipped_countries"]) == 1
    assert {c[1]["regionCode"] for c in post.calls}.isdisjoint(st["skipped_countries"])


def test_ac2_no_truncation_when_within_cap(tmp_path):
    st, _, _ = run(tmp_path)
    assert st["truncated"] is False
    assert st["skipped_countries"] == []


def test_ac2_one_run_per_build_in_fetch():
    src = (ROOT / "cap_alerts/fetch.py").read_text()
    assert src.count("google_flood.build(") == 1


def test_ac2_no_countries_with_people_data_makes_no_request(tmp_path):
    post = Poster()
    st = build(tmp_path, post)
    assert post.calls == []
    assert st["ok"] is False


# AC3
def test_ac3_one_record_per_gauge_with_status(tmp_path):
    _, doc, _ = run(tmp_path)
    recs = by_id(doc)
    assert len(doc["records"]) == len(recs) == 4
    assert all(i.startswith("subhybas_") for i in recs)
    assert recs["subhybas_4120034560"]["flood_status"]["severity"] == "SEVERE"
    assert recs["subhybas_4120041230"]["flood_status"]["severity"] == "NO_FLOODING"
    assert recs["subhybas_4120052210"]["flood_status"]["severity"] == "ABOVE_NORMAL"
    assert recs["subhybas_4120060001"]["flood_status"]["severity"] == "UNKNOWN"
    assert recs["subhybas_4120034560"]["flood_status"]["forecast_trend"] == "RISE"


def test_ac3_source_signal_type_and_data_date(tmp_path):
    _, doc, _ = run(tmp_path)
    for r in doc["records"]:
        assert r["source"] == "Google Flood Forecasting"
        assert r["signal_type"] == "automatic"
        assert "data_date" in r
    r = by_id(doc)["subhybas_4120034560"]
    assert r["data_date"] == "2026-12-21T06:00:00Z"
    assert doc["data_date"] == "2026-12-21T06:00:00Z"


def test_ac3_region_join(tmp_path):
    st, doc, _ = run(tmp_path)
    recs = by_id(doc)
    r = recs["subhybas_4120034560"]
    assert (r["region_id"], r["country_code"], r["pcode"]) == ("BD-F", "BD", "BD55")
    r = recs["subhybas_4120060001"]  # outside every region
    assert r["region_id"] is None and r["pcode"] is None
    assert st["joined"] == 3 and st["records"] == 4


def test_ac3_each_record_links_to_flood_hub(tmp_path):
    _, doc, _ = run(tmp_path)
    for r in doc["records"]:
        assert r["link"].startswith("https://") and r["id"] in r["link"]


def test_ac3_duplicate_gauge_listed_once(tmp_path):
    class Dup(Poster):
        def __call__(self, url, body, key):
            if url == gf.GAUGES_URL:
                self.calls.append((url, dict(body), key))
                return sample("gauges_BD_page1.json") | {"nextPageToken": ""}
            return super().__call__(url, body, key)

    people(tmp_path)
    post = Dup()
    build(tmp_path, post)
    doc = json.loads((tmp_path / "google_flood.json").read_text())
    assert len(doc["records"]) == 2


# AC4
def test_ac4_no_key_no_request_no_file(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_FLOOD_API_KEY", raising=False)
    people(tmp_path)
    post = Poster()
    st = gf.build(tmp_path, NOW, post=post, locator=LOCATOR, pcodes=PCODES)
    assert post.calls == []
    assert st["status"] == "not configured"
    assert st["ok"] is False and st["requests"] == 0
    assert not (tmp_path / "google_flood.json").exists()


def test_ac4_key_read_from_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("GOOGLE_FLOOD_API_KEY", KEY)
    people(tmp_path)
    post = Poster()
    st = gf.build(tmp_path, NOW, post=post, locator=LOCATOR, pcodes=PCODES)
    assert post.calls and {c[2] for c in post.calls} == {KEY}
    assert st["status"] != "not configured"


def test_ac4_empty_key_is_not_configured(tmp_path, monkeypatch):
    monkeypatch.setenv("GOOGLE_FLOOD_API_KEY", "")
    people(tmp_path)
    post = Poster()
    st = gf.build(tmp_path, NOW, post=post, locator=LOCATOR, pcodes=PCODES)
    assert post.calls == [] and st["status"] == "not configured"


def test_ac4_key_never_in_body_or_output(tmp_path):
    st, _, post = run(tmp_path)
    for url, body, _ in post.calls:
        assert KEY not in url and KEY not in json.dumps(body)
    assert KEY not in json.dumps(st)
    assert KEY not in (tmp_path / "google_flood.json").read_text()


def test_ac4_key_only_from_env_var_name():
    assert gf.ENV_KEY == "GOOGLE_FLOOD_API_KEY"
    src = (ROOT / "cap_alerts/google_flood.py").read_text()
    assert src.count("os.environ") == 1


def test_ac4_failure_masks_key_and_does_not_raise(tmp_path):
    def boom(url, body, key):
        raise RuntimeError(f"403 for key {key}")

    people(tmp_path)
    st = build(tmp_path, boom)
    assert st["ok"] is False
    assert KEY not in json.dumps(st)
    assert st["failed_countries"]


def test_ac4_fetch_puts_google_flood_in_status_json():
    src = (ROOT / "cap_alerts/fetch.py").read_text()
    assert 'status["google_flood"] = google_flood.build(' in src


# AC5
def test_ac5_samples_work_without_network(tmp_path, monkeypatch):
    import requests

    def no_net(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(requests.Session, "request", no_net)
    st, doc, _ = run(tmp_path)
    assert st["ok"] is True and len(doc["records"]) == 4


def test_ac5_status_block_with_samples(tmp_path):
    st, _, _ = run(tmp_path)
    assert st["ok"] is True and st["error"] is None
    assert st["countries_requested"] == 1 and st["failed_countries"] == []


# edge cases
@pytest.mark.parametrize("bad", [[], None, "x", 5])
def test_edge_wrong_type_response_does_not_raise(tmp_path, bad):
    people(tmp_path)
    st = build(tmp_path, lambda u, b, k: bad)
    assert st["ok"] is False


def test_edge_empty_response_is_ok_with_zero_records(tmp_path):
    people(tmp_path)
    st = build(tmp_path, lambda u, b, k: {})
    assert st["records"] == 0 and st["ok"] is True


def test_edge_malformed_gauges_skipped():
    gauges = [
        {"gaugeId": "subhybas_1", "location": {"latitude": "x", "longitude": 1}},
        {"gaugeId": "", "location": {"latitude": 1, "longitude": 1}},
        {"gaugeId": "subhybas_2"},
        {"gaugeId": "subhybas_3", "location": {"latitude": 1, "longitude": 2}},
    ]
    recs = gf.merge(gauges, [{"gaugeId": "subhybas_3", "severity": "BOGUS"}])
    assert [r["id"] for r in recs] == ["subhybas_3"]
    assert recs[0]["flood_status"]["severity"] == "UNKNOWN"


def test_edge_missing_people_summary(tmp_path):
    assert gf.people_countries(tmp_path / "nope") == []
