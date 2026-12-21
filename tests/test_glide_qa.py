"""QA tests for AGPT-68 (GLIDE disaster numbers), from the acceptance criteria."""

import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from cap_alerts import glide

ROOT = Path(__file__).parent.parent
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 20)


def rec(**kw):
    base = {
        "year": 2026,
        "month": 12,
        "day": 1,
        "number": "2026-000001",
        "glidenumber": "FL-2026-000001-TST",
        "event": "FL",
        "geocode": "TST",
        "docid": 5,
        "location": "L",
    }
    base.update(kw)
    return base


def parse(rows, iso2=None):
    return glide.parse(json.dumps({"glideset": rows}), TODAY, iso2 or {"TST": "TS"})


def getter(rows):
    return lambda url, params: json.dumps({"glideset": rows})


# Criterion 1: terms and decision recorded
def test_c1_terms_and_decisions_recorded_in_data_sources():
    text = (ROOT / "docs/research/data-sources.md").read_text()
    row = next(line for line in text.splitlines() if "GLIDE](" in line)
    assert "ADRC" in row and "secondary analysis" in row
    assert "owner" in row.lower() and "confirmation" in row
    rw = next(line for line in text.splitlines() if "ReliefWeb API](" in line)
    assert "Not used" in rw


def test_c1_reserved_fields_documented_in_module():
    for field in ("killed", "injured", "affected", "homeless", "destroyedhouses"):
        assert field in glide.__doc__
        assert field in glide.RESERVED


# Criterion 2: type, number, date, link
def test_c2_every_record_has_type_number_date_and_link():
    (r,) = parse([rec()])
    assert r["event_name"] == "Flood" and r["glide"] == "FL-2026-000001-TST"
    assert r["event_date"] == "2026-12-01"
    assert r["url"].endswith("details.jsp?glide=5")


def test_c2_unknown_event_type_falls_back_to_code():
    (r,) = parse([rec(event="ZZ")])
    assert r["event_name"] == "ZZ"


def test_c2_window_edges_inclusive_and_future_excluded():
    rows = [
        rec(year=2026, month=9, day=21, glidenumber="A"),  # exactly 90 days
        rec(year=2026, month=9, day=20, glidenumber="B"),  # 91 days
        rec(year=2026, month=12, day=20, glidenumber="C"),  # today
        rec(year=2026, month=12, day=21, glidenumber="D"),  # future
    ]
    assert [r["glide"] for r in parse(rows)] == ["A", "C"]


def test_c2_missing_docid_gives_empty_link():
    (r,) = parse([rec(docid=None)])
    assert r["url"] == ""


# Criterion 3: structured API, source, data date, join, status
def test_c3_records_carry_source_credit_and_data_date():
    (r,) = parse([rec(Modified="2026-12-10 00:00")])
    assert (r["source"], r["credit"], r["data_date"]) == (
        "GLIDE",
        "GLIDEnumber (ADRC)",
        "2026-12-10",
    )


def test_c3_data_date_defaults_to_run_day():
    (r,) = parse([rec()])
    assert r["data_date"] == "2026-12-20"


def test_c3_join_by_iso3_is_case_insensitive():
    (r,) = parse([rec(geocode="tst")])
    assert r["iso3"] == "TST" and r["country_code"] == "TS"


def test_c3_reserved_fields_never_in_records():
    row = rec(killed=1, injured=2, affected=3, homeless=4, destroyedhouses=5)
    row["comments"] = "secret news"
    (r,) = parse([row])
    assert not glide.RESERVED & r.keys()
    assert "comments" not in r and "secret news" not in json.dumps(r)


@pytest.mark.parametrize("text", ['{"glideset": []}', "{}", "[]"])
def test_c3_empty_or_wrongly_shaped_input_gives_no_records(text):
    assert glide.parse(text, TODAY, {}) == []


def test_c3_invalid_json_raises_value_error():
    with pytest.raises(ValueError):
        glide.parse("<html>", TODAY, {})


def test_c3_empty_result_summary(tmp_path):
    out = tmp_path / "g.json"
    s = glide.build_glide(out, get=getter([]), now=NOW, iso2_of={})
    assert s["records"] == 0 and s["share_joined"] == 0.0 and s["data_date"] == ""
    assert glide.status_block(out)["ok"] is True


def test_c3_status_block_reports_error_for_non_dict_summary(tmp_path):
    p = tmp_path / "g.json"
    p.write_text('{"summary": 3}')
    b = glide.status_block(p)
    assert b["ok"] is False and b["error"]


def test_c3_status_block_has_summary_fields(tmp_path):
    out = tmp_path / "g.json"
    glide.build_glide(out, get=getter([rec()]), now=NOW, iso2_of={"TST": "TS"})
    b = glide.status_block(out)
    for key in (
        "requests",
        "records",
        "countries",
        "joined",
        "share_joined",
        "data_date",
        "ok",
    ):
        assert key in b
    assert b["share_joined"] == 1.0


def test_c3_status_json_includes_glide_when_file_present(tmp_path):
    from test_fetcher import run

    status, _, _ = run(tmp_path, {})
    assert status["glide"]["ok"] is False
    people = tmp_path / "people"
    people.mkdir()
    glide.build_glide(
        people / "glide.json", get=getter([rec()]), now=NOW, iso2_of={"TST": "TS"}
    )
    assert glide.status_block(people / "glide.json")["records"] == 1


def test_c3_query_uses_the_json_api_only():
    assert glide.API.endswith("jsonglideset.jsp")
    assert not glide.RESERVED & glide.query(TODAY).keys()


# Criterion 4: weekly job
def test_c4_workflow_runs_glide_step_that_cannot_lose_other_files():
    text = (ROOT / ".github/workflows/people-data.yml").read_text()
    assert "python -m cap_alerts.glide --out people/glide.json" in text
    step = text.split("Fetch GLIDE disaster numbers")[1].split("- name:")[0]
    assert "continue-on-error: true" in step
    assert "timeout-minutes" in step
    assert text.index("cap_alerts.glide --out") < text.index("upload-artifact")


def test_c4_cli_writes_file_and_returns_zero(tmp_path, monkeypatch):
    real = glide.build_glide
    monkeypatch.setattr(
        glide,
        "build_glide",
        lambda out: real(out, get=getter([]), now=NOW, iso2_of={}),
    )
    out = tmp_path / "sub" / "glide.json"
    assert glide.main(["--out", str(out)]) == 0
    assert json.loads(out.read_text())["source"] == "GLIDE"


def test_c4_cli_returns_one_on_source_error(tmp_path, monkeypatch):
    def boom(out):
        raise glide.SourceError("HTTP 500")

    monkeypatch.setattr(glide, "build_glide", boom)
    assert glide.main(["--out", str(tmp_path / "g.json")]) == 1


def test_c4_http_errors_become_source_error(monkeypatch):
    import requests

    class Resp:
        status_code = 503
        text = ""

    class Session:
        def __init__(self):
            self.headers = {}

        def get(self, *args, **kwargs):
            return Resp()

    monkeypatch.setattr(requests, "Session", Session)
    with pytest.raises(glide.SourceError):
        glide.http_text()("http://x", {})


# Criterion 5: no network
def test_c5_build_uses_only_the_injected_getter(tmp_path, monkeypatch):
    import requests

    def no_net(*args, **kwargs):
        raise AssertionError("network used")

    monkeypatch.setattr(requests.Session, "get", no_net)
    sample = (ROOT / "tests/samples/glide/glideset.json").read_text()
    s = glide.build_glide(
        tmp_path / "g.json", get=lambda u, p: sample, now=NOW, iso2_of={}
    )
    assert s["records"] == 2
