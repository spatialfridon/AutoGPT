"""People data from HDX HAPI: newest figures per admin-1 area, joined by P-code."""

import json

import pytest

from cap_alerts import people

APP_ID = "dGVzdA=="  # placeholder, not a real identifier

PCODES = {
    "source": {"name": "test"},
    "regions": {
        "AF-KAB": {"pcode": "AF01", "pcode_v2": "AFG.001", "admin_level": 1},
        "AF-KAP": {"pcode": "AF02", "pcode_v2": "AFG.002", "admin_level": 1},
        "SO-AW": {"pcode": "SO1101", "pcode_v2": "SOM.001.001", "admin_level": 2},
    },
}


def row(code, start, **kw):
    base = {
        "location_code": code[:2] == "AF" and "AFG" or "SOM",
        "admin1_code": code,
        "admin1_name": {"AF01": "Kabul", "AF02": "Kapisa", "AF09": "Nowhere"}.get(
            code, code
        ),
        "admin_level": 1,
        "reference_period_start": f"{start}-01-01T00:00:00",
        "reference_period_end": f"{start}-12-31T23:59:59",
    }
    base.update(kw)
    return base


POPULATION = [
    row("AF01", 2020, population=5000000, resource_hdx_id="r-pop"),
    row("AF01", 2022, population=5500000, resource_hdx_id="r-pop"),
    row("AF09", 2022, population=10, resource_hdx_id="r-pop"),
]
NEEDS = [
    row("AF01", 2025, population=2580711, category="total", resource_hdx_id="r-pin"),
    row("AF01", 2025, population=900000, category="Children", resource_hdx_id="r-pin"),
    row("AF02", 2025, population=100, category="total", resource_hdx_id="r-closed"),
]
IPC = [
    row("AF01", 2024, ipc_phase="3", population_in_phase=1, resource_hdx_id="r-ipc"),
    row(
        "AF01", 2025, ipc_phase="3", population_in_phase=157349, resource_hdx_id="r-ipc"
    ),
    row(
        "AF01", 2025, ipc_phase="4", population_in_phase=39337, resource_hdx_id="r-ipc"
    ),
    row(
        "AF01",
        2025,
        ipc_phase="3+",
        population_in_phase=196686,
        resource_hdx_id="r-ipc",
    ),
    row(
        "AF01", 2025, ipc_phase="1", population_in_phase=300000, resource_hdx_id="r-ipc"
    ),
    row(
        "AF01",
        2025,
        ipc_phase="all",
        population_in_phase=786745,
        resource_hdx_id="r-ipc",
    ),
]
RESOURCES = {
    "r-pop": ("d-pop", "Afghanistan - Population", "UNFPA", "cc-by-igo"),
    "r-pin": ("d-pin", "Humanitarian Needs", "OCHA", "cc-by-igo"),
    "r-ipc": ("d-ipc", "Acute Food Insecurity", "IPC", "other-pd-nr"),
    "r-closed": ("d-closed", "Restricted numbers", "Someone", "hdx-other"),
}


class FakeHapi:
    def __init__(self):
        self.calls = []

    def __call__(self, url, params):
        self.calls.append((url, dict(params)))
        if url == people.HDX_PACKAGE:
            lic = {v[0]: v[3] for v in RESOURCES.values()}[params["id"]]
            return {"result": {"license_id": lic, "license_title": lic.upper()}}
        assert params["app_identifier"] == APP_ID
        path = url.removeprefix(people.HAPI + "/")
        if path == "metadata/resource":
            ds, title, provider, _ = RESOURCES[params["resource_hdx_id"]]
            return {
                "data": [
                    {
                        "dataset_hdx_id": ds,
                        "dataset_hdx_title": title,
                        "dataset_hdx_provider_name": provider,
                        "dataset_hdx_link": f"https://data.humdata.org/dataset/{ds}",
                        "update_date": "2026-12-15T11:24:26",
                    }
                ]
            }
        data = {
            people.QUERIES["population"][0]: POPULATION,
            people.QUERIES["people_in_need"][0]: NEEDS,
            people.QUERIES["ipc"][0]: IPC,
        }[path]
        return {"data": data[params["offset"] : params["offset"] + params["limit"]]}


@pytest.fixture
def built(tmp_path):
    fake = FakeHapi()
    summary = people.build_people(
        tmp_path, APP_ID, get=fake, pcodes=PCODES, sleep=lambda s: None
    )
    return tmp_path, summary, fake


def kabul(out):
    data = json.loads((out / "AFG.json").read_text())
    return data, next(r for r in data["regions"] if r["pcode"] == "AF01")


def test_writes_one_file_per_country_with_matched_regions(built):
    out, summary, _ = built
    assert sorted(p.name for p in out.iterdir()) == ["AFG.json", "summary.json"]
    data, region = kabul(out)
    assert region["region_ids"] == ["AF-KAB"]
    assert data["country"] == "AFG"


def test_newest_reference_period_wins(built):
    _, region = kabul(built[0])
    assert region["population"]["value"] == 5500000
    assert region["population"]["reference_period"] == {
        "start": "2022-01-01",
        "end": "2022-12-31",
    }
    assert region["ipc"]["phases"]["3"] == 157349


def test_people_in_need_uses_the_total_only(built):
    _, region = kabul(built[0])
    assert region["people_in_need"]["value"] == 2580711


def test_every_figure_keeps_source_dataset_licence_and_period(built):
    _, region = kabul(built[0])
    for kind in ("population", "people_in_need", "ipc"):
        fig = region[kind]
        assert fig["source"] == "HDX HAPI"
        assert fig["dataset"] and fig["provider"] and fig["licence"]
        assert fig["dataset_url"].startswith("https://data.humdata.org/dataset/")
        assert fig["reference_period"]["start"]
        assert fig["data_date"] == "2026-12-15"
    assert region["source"] == "HDX HAPI"
    assert region["reference_period"] == {"start": "2022-01-01", "end": "2025-12-31"}


def test_ipc_keeps_phases_3_to_5_and_marks_its_basis(built):
    _, region = kabul(built[0])
    ipc = region["ipc"]
    assert ipc["phases"] == {"3": 157349, "4": 39337, "3+": 196686}
    assert ipc["basis"] == "people_per_phase"
    assert ipc["analysis_period"] == {"start": "2025-01-01", "end": "2025-12-31"}
    assert ipc["population_analysed"] == 786745


def test_missing_data_stays_missing(built):
    _, region = kabul(built[0])
    assert "5" not in region["ipc"]["phases"]  # not published, not zero
    data, _ = kabul(built[0])
    kapisa = [r for r in data["regions"] if r["pcode"] == "AF02"]
    assert kapisa == []  # its only figure has a closed licence


def test_closed_licence_is_skipped_and_reported(built):
    _, summary, _ = built
    assert summary["datasets_skipped_for_licence"] == ["Restricted numbers"]


def test_unmatched_areas_are_counted_and_reported(built):
    out, summary, _ = built
    data, _ = kabul(out)
    assert data["unmatched"] == [{"pcode": "AF09", "name": "Nowhere"}]
    assert summary["regions_joined"] == 1
    assert summary["regions_unmatched"] == 1
    assert summary["share_joined"] == 0.5
    assert summary["by_country"]["AFG"] == {
        "regions": 1,
        "unmatched": 1,
        "share_joined": 0.5,
    }


def test_admin_2_pcodes_are_not_used_for_admin_1_joins():
    assert "SO1101" not in people.pcode_index(PCODES)
    assert people.pcode_index(PCODES)["AFG.001"] == ["AF-KAB"]


def test_identifier_never_written_to_files(built):
    out, _, _ = built
    for p in out.iterdir():
        text = p.read_text()
        assert APP_ID not in text
        assert "app_identifier" not in text


def test_pages_through_results(tmp_path, monkeypatch):
    monkeypatch.setattr(people, "PAGE", 2)
    fake = FakeHapi()
    people.build_people(tmp_path, APP_ID, get=fake, pcodes=PCODES, sleep=lambda s: None)
    offsets = [
        p["offset"] for u, p in fake.calls if u.endswith(people.QUERIES["ipc"][0])
    ]
    assert offsets == [0, 2, 4, 6]


def test_waits_between_calls(tmp_path):
    waits = []
    people.build_people(
        tmp_path, APP_ID, get=FakeHapi(), pcodes=PCODES, sleep=waits.append
    )
    assert waits and all(w >= 1.0 for w in waits)


def test_missing_identifier_is_an_error(tmp_path):
    with pytest.raises(people.SourceError):
        people.build_people(tmp_path, "", get=FakeHapi(), pcodes=PCODES)


def test_error_message_hides_the_request_address(monkeypatch):
    class Boom:
        headers = {}

        def get(self, url, params, timeout):
            raise people.requests.ConnectionError(f"{url}?app_identifier=SECRET")

    monkeypatch.setattr(people.requests, "Session", Boom)
    with pytest.raises(people.SourceError) as err:
        people.http_json()("https://hapi.humdata.org/x", {"app_identifier": "SECRET"})
    assert "SECRET" not in str(err.value)


def test_status_block_reads_the_summary(built):
    out, _, _ = built
    block = people.status_block(out)
    assert block["ok"] is True
    assert block["source"] == "HDX HAPI"
    assert block["data_date"] == "2026-12-15"
    assert "by_country" not in block


def test_status_block_without_people_data(tmp_path):
    block = people.status_block(tmp_path / "people")
    assert block == {
        "source": "HDX HAPI",
        "ok": False,
        "error": "no people data in this build",
    }


def test_main_fails_without_identifier(monkeypatch, tmp_path):
    monkeypatch.delenv("HAPI_APP_IDENTIFIER", raising=False)
    assert people.main(["--out", str(tmp_path)]) == 1


def test_build_lists_people_data_in_status_json(tmp_path, built):
    import shutil

    from tests.test_fetcher import run

    out, _, _ = built
    shutil.copytree(out, tmp_path / "data" / "people")
    status, _, _ = run(tmp_path, {})
    assert status["people"]["ok"] is True
    assert status["people"]["regions_joined"] == 1


def test_build_without_people_data_says_so(tmp_path):
    from tests.test_fetcher import run

    status, _, _ = run(tmp_path, {})
    assert status["people"]["ok"] is False


def _session_returning(status, json_error=False):
    class Resp:
        status_code = status

        def json(self):
            if json_error:
                raise ValueError("Expecting value: SECRET")
            return dict(data=[])

    class Sess:
        headers = {}

        def get(self, url, params, timeout):
            return Resp()

    return Sess


def test_non_json_reply_is_a_clean_source_error(monkeypatch):
    monkeypatch.setattr(people.requests, "Session", _session_returning(200, True))
    with pytest.raises(people.SourceError) as err:
        people.http_json()("https://hapi.humdata.org/x", {"app_identifier": "SECRET"})
    assert "not JSON" in str(err.value)
    assert "SECRET" not in str(err.value)


def test_non_200_reply_is_a_source_error(monkeypatch):
    monkeypatch.setattr(people.requests, "Session", _session_returning(500))
    with pytest.raises(people.SourceError, match="HTTP 500"):
        people.http_json()("https://hapi.humdata.org/x", {})


@pytest.mark.parametrize("content", ["{not json", "[1, 2]", "null", ""])
def test_status_block_with_unreadable_summary(tmp_path, content):
    (tmp_path / "summary.json").write_text(content, encoding="utf-8")
    block = people.status_block(tmp_path)
    assert block["ok"] is False
    assert block["error"] == "people summary is unreadable"


def test_status_block_with_non_utf8_summary(tmp_path):
    (tmp_path / "summary.json").write_bytes(b"\xff\xfe\x00bad")
    assert people.status_block(tmp_path)["ok"] is False


def test_main_exits_1_on_non_json_reply(monkeypatch, tmp_path, caplog):
    monkeypatch.setenv("HAPI_APP_IDENTIFIER", "SECRET")
    monkeypatch.setattr(people.requests, "Session", _session_returning(200, True))
    monkeypatch.setattr(people.time, "sleep", lambda s: None)
    assert people.main(["--out", str(tmp_path / "p")]) == 1
    assert "SECRET" not in caplog.text
