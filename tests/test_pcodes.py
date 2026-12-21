"""AGPT-45: HDX COD-AB P-codes on our regions, boundary set and match share per
country. No network: small fixtures only."""

import json

from test_fetcher import cap_xml, rfc822, rss, run

from cap_alerts import build_pcodes, fetch, regions

REGIONS = [
    {"id": "AF-KAB", "cc": "AF", "name": "Kabul", "codes": ["AFG-1741"]},
    {"id": "AF-HER", "cc": "AF", "name": "Herat", "codes": ["AFG-1742"]},
    {"id": "PH-ABR", "cc": "PH", "name": "Abra", "codes": ["PHL-1"]},
    {"id": "PH-BUK", "cc": "PH", "name": "Bukidnon", "codes": ["PHL-2"]},
    {"id": "PH-CEB", "cc": "PH", "name": "Cebu", "codes": ["PHL-3"]},
    {"id": "XX-ONE", "cc": "XX", "name": "Same", "codes": ["XXX-1"]},
    {"id": "XX-TWO", "cc": "XX", "name": "Other", "codes": ["XXX-2"]},
]


def row(loc, level, pcode, name, legacy=""):
    return {
        "Location": loc,
        "Admin Level": str(level),
        "P-Code": pcode,
        "Legacy P-Code": legacy,
        "Name": name,
        "Valid from date": "2026-06-23",
    }


ROWS = [
    row("AFG", 1, "AFG.001", "Kabul", "AF01"),
    row("AFG", 1, "AFG.032", "Hirat", "AF32"),
    row("PHL", 1, "PHL.001", "Region I (Ilocos)", "PH01"),
    row("PHL", 2, "PHL.014.001", "Abra", "PH14001"),
    row("PHL", 2, "PHL.010.013", "Bukidnon", "PH10013"),
    row("XXX", 1, "XXX.001", "Same"),
    row("XXX", 1, "XXX.002", "Same"),
    row("XXX", 1, "XXX.003", "Other", "2804754"),
]


def result():
    return build_pcodes.match(REGIONS, build_pcodes.read_pcodes(ROWS), "2026-12-18")


def test_region_gets_short_pcode_and_new_form():
    kabul = result()["regions"]["AF-KAB"]
    assert kabul["pcode"] == "AF01"
    assert kabul["pcode_v2"] == "AFG.001"
    assert kabul["admin_level"] == 1


def test_admin_2_is_used_when_admin_1_names_do_not_fit():
    out = result()["regions"]
    assert out["PH-ABR"]["pcode"] == "PH14001"
    assert out["PH-ABR"]["admin_level"] == 2


def test_unmatched_and_ambiguous_names_get_no_pcode():
    out = result()["regions"]
    assert "AF-HER" not in out  # "Herat" vs "Hirat": no guessing
    assert "PH-CEB" not in out
    assert "XX-ONE" not in out  # two places called "Same"


def test_numeric_legacy_code_falls_back_to_the_new_form():
    assert result()["regions"]["XX-TWO"]["pcode"] == "XXX.003"


def test_boundary_set_per_country_follows_the_share_matched():
    countries = result()["countries"]
    assert countries["AF"] == {"boundary_set": "cod-ab", "regions": 2, "with_pcode": 1}
    assert countries["PH"]["boundary_set"] == "cod-ab"  # 2 of 3
    assert countries["XX"]["boundary_set"] == "cod-ab"  # 1 of 2


def test_source_and_data_date_are_kept():
    out = result()
    assert out["data_date"] == "2026-12-18"
    assert out["source"]["licence"] == "CC BY-IGO 3.0"
    assert "humdata.org" in out["source"]["url"]


def test_committed_pcode_file_is_valid():
    data = json.loads(regions.PCODES.read_text(encoding="utf-8"))
    assert data["source"]["name"] and data["data_date"]
    assert len(data["regions"]) > 1000
    assert all(
        v["boundary_set"] in ("cod-ab", "natural-earth")
        for v in data["countries"].values()
    )


# Build output ------------------------------------------------------------------
FAKE_PCODES = {
    "source": {"name": "test", "url": "https://x.test", "licence": "CC BY-IGO 3.0"},
    "data_date": "2026-12-18",
    "regions": {"BH-13": {"pcode": "BH13", "pcode_v2": "BHR.013"}},
    "countries": {"BH": {"boundary_set": "cod-ab", "regions": 5, "with_pcode": 1}},
}


def test_status_regions_and_areas_carry_pcodes(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "default_pcodes", lambda: FAKE_PCODES)
    placed = cap_xml(ident="placed", polygon=None).replace(
        "<areaDesc>Test area</areaDesc>", "<areaDesc>Capital</areaDesc>"
    )
    unplaced = cap_xml(ident="unplaced", polygon=None)
    pages = {
        "https://feeds.test/bh.xml": rss(
            [
                ("a", "https://feeds.test/a.xml", rfc822(1)),
                ("b", "https://feeds.test/b.xml", rfc822(1)),
            ]
        ),
        "https://feeds.test/a.xml": placed,
        "https://feeds.test/b.xml": unplaced,
        "https://feeds.test/down.xml": rss([]),
    }
    status, _, _ = run(tmp_path, pages)
    assert status["match_share_by_country"] == {"BH": 0.5}
    assert status["boundary_set_by_country"] == {"BH": "cod-ab"}
    assert status["pcodes"]["data_date"] == "2026-12-18"
    data = tmp_path / "data"
    region = json.loads((data / "regions.json").read_text())["regions"]["BH-13"]
    assert region["pcode"] == "BH13"
    areas = json.loads((data / "areas.geojson").read_text())["features"]
    by_alert = {a["properties"]["alert_id"]: a["properties"]["pcodes"] for a in areas}
    assert by_alert == {"placed": ["BH13"], "unplaced": []}


def test_country_without_pcodes_is_natural_earth():
    sets = regions.boundary_set_by_country({"ZZ": 1.0}, FAKE_PCODES)
    assert sets == {"ZZ": "natural-earth"}


# QA additions: edge cases and the licence criterion ------------------------------
def test_empty_input_gives_empty_result():
    out = build_pcodes.match([], build_pcodes.read_pcodes([]), "2026-12-18")
    assert out["regions"] == {} and out["countries"] == {}


def test_rows_with_other_levels_or_blank_names_are_ignored():
    rows = [
        row("AFG", 0, "AFG", "Afghanistan"),
        row("AFG", 3, "AFG.1.1.1", "X"),
        row("AFG", 1, "AFG.009", "  "),
    ]
    assert build_pcodes.read_pcodes(rows) == {}


def test_region_without_iso3_gets_no_pcode():
    odd = [{"id": "QQ-1", "cc": "QQ", "name": "Kabul", "codes": []}]
    out = build_pcodes.match(odd, build_pcodes.read_pcodes(ROWS), "d")
    assert out["regions"] == {}
    assert out["countries"]["QQ"]["boundary_set"] == "natural-earth"


def test_committed_file_counts_agree_and_use_cod_ab_threshold():
    data = json.loads(regions.PCODES.read_text(encoding="utf-8"))
    assert sum(c["with_pcode"] for c in data["countries"].values()) == len(
        data["regions"]
    )
    for c in data["countries"].values():
        want = "cod-ab" if c["with_pcode"] / c["regions"] >= 0.5 else "natural-earth"
        assert c["boundary_set"] == want


def test_licence_and_attribution_are_documented():
    from pathlib import Path

    doc = Path(__file__).parent.parent / "docs/research/data-sources.md"
    text = doc.read_text(encoding="utf-8")
    assert "CC BY-IGO" in text and "global-pcodes" in text


def test_ambiguous_admin_1_name_does_not_fall_through_to_admin_2():
    regions = [{"id": "ZZ-A", "cc": "ZZ", "name": "Twin", "codes": ["ZZZ-1"]}]
    rows = [
        row("ZZZ", 1, "ZZZ.001", "Twin"),
        row("ZZZ", 1, "ZZZ.002", "Twin"),
        row("ZZZ", 2, "ZZZ.001.001", "Twin"),
    ]
    out = build_pcodes.match(regions, build_pcodes.read_pcodes(rows), "")
    assert out["regions"] == {}
