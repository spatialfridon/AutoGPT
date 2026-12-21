"""QA for AGPT-94: Copernicus GFM feasibility check (docs, evidence, script).

No network: the script is loaded by path and only its pure functions are used.
"""

import importlib.util
import json
import sys
import types
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT / "docs" / "research" / "data-sources.md"
EVIDENCE = ROOT / "docs" / "research" / "evidence" / "gfm-2026-12-19.json"
SCRIPT = ROOT / "scripts" / "gfm-measure.py"


@pytest.fixture(scope="module")
def gfm():
    try:
        import requests  # noqa: F401
    except ImportError:  # the script imports requests at top level
        sys.modules.setdefault("requests", types.SimpleNamespace(
            Session=lambda: types.SimpleNamespace(headers={}), Response=object))
    spec = importlib.util.spec_from_file_location("gfm_measure", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def doc():
    return DOC.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def evidence():
    return json.loads(EVIDENCE.read_text(encoding="utf-8"))


# --- figures in PR body match evidence and doc ---------------------------------


def test_evidence_counts_match_pr_body(evidence):
    assert evidence["day"] == "2026-12-19"
    assert evidence["search"]["items"] == 2302
    assert evidence["search"]["items_with_anomaly_detected"] == 540


def test_evidence_access_without_login(evidence):
    a = evidence["asset_access"]
    assert a["head_status"] == 200
    assert a["range_status"] == 206
    assert a["login_needed"] is False
    assert a["rate_limit_headers_seen"] is False


def test_evidence_tile_size_mean_is_043_mb(evidence):
    sizes = evidence["whole_tile_bytes_sample_of_20"]
    assert len(sizes) == 20
    assert 0.42 <= sum(sizes) / len(sizes) / 1e6 <= 0.44


def test_evidence_block_bytes_are_5_to_9_kb(evidence):
    sample = evidence["overview_1875px_block_bytes_sample_of_8_anomaly_tiles"]
    assert all(4500 <= s["bytes"] <= 9000 for s in sample)


def test_evidence_geotiff_is_zstd_512_with_six_levels(evidence):
    g = evidence["geotiff_layout"]
    assert g["compression_name"] == "ZSTD"
    assert g["block_px"] == 512
    assert len(g["ifd_widths_px"]) == 6


def test_evidence_declares_runtime_not_measured(evidence):
    assert any("runtime" in x for x in evidence["not_measured"])


def test_doc_has_gfm_section_and_ticket(doc):
    assert "## Copernicus GFM feasibility (AGPT-94)" in doc


def test_doc_figures_match_evidence(doc):
    assert "2,302" in doc and "540" in doc
    assert "stac.eodc.eu" in doc and "collection" in doc.lower()


def test_doc_links_to_evidence_and_script(doc):
    assert "evidence/gfm-2026-12-19.json" in doc
    assert "scripts/gfm-measure.py" in doc


def test_doc_licence_notice_exact(doc):
    assert (
        "Contains modified Copernicus Emergency Management Service information "
        "[year]" in doc
    )


def test_doc_stop_rule_20_minutes(doc):
    assert "Stop rule" in doc
    assert "more than 20 minutes" in doc
    assert "not feasible" in doc


def test_doc_runtime_stated_as_not_measured(doc):
    assert "runtime not yet measured" in doc.lower()


def test_doc_says_portal_not_used(doc):
    assert "portal.gfm.eodc.eu" in doc
    assert "Not used" in doc


def test_doc_licence_sentence_is_well_formed(doc):
    """Edge: the licence bullet should not be a broken sentence."""
    line_start = doc.index("- **Licence**")
    bullet = doc[line_start : doc.index("- **Rate limits**")]
    # "were read from the [CEMS terms] give free access" has no subject/verb fit.
    assert "were read from the" not in bullet or "give free access" not in bullet


# --- no production code, no secrets ------------------------------------------


def test_script_is_outside_production_dirs():
    assert SCRIPT.parent.name == "scripts"
    assert not list((ROOT / "cap_alerts").glob("*gfm*"))
    assert not list((ROOT / "site").glob("*gfm*"))


def test_script_needs_no_key_or_login():
    text = SCRIPT.read_text(encoding="utf-8").lower()
    for word in ("api_key", "apikey", "password", "authorization", "token"):
        assert word not in text


# --- script constants claimed in PR body ---------------------------------------


def test_block_size_is_32kb(gfm):
    assert gfm.BLOCK == 32 * 1024


def test_collection_and_asset(gfm):
    assert gfm.COLLECTION == "GFM"
    assert gfm.ASSET == "ensemble_flood_extent"
    assert gfm.STAC == "https://stac.eodc.eu/api/v1"


def test_example_date_in_docstring(gfm):
    assert "--date 2026-12-19" in gfm.__doc__


def test_search_limit_is_500(gfm, monkeypatch):
    bodies = []

    class Resp:
        status_code = 200
        headers = {}

        def raise_for_status(self):
            pass

        def json(self):
            return {"features": [], "links": []}

    monkeypatch.setattr(
        gfm.session, "post", lambda url, json=None, **k: bodies.append(json) or Resp()
    )
    items, pages = gfm.search_day(date(2026, 12, 19), None)
    assert (items, pages) == ([], 1)
    assert bodies[0]["limit"] == 500
    assert bodies[0]["collections"] == ["GFM"]
    assert bodies[0]["datetime"].startswith("2026-12-19T00:00:00Z/2026-12-19")


def test_search_follows_pages(gfm, monkeypatch):
    class Resp:
        status_code = 200
        headers = {}

        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

    nxt = {"rel": "next", "href": "https://x/next", "method": "GET"}
    monkeypatch.setattr(
        gfm.session, "post",
        lambda *a, **k: Resp({"features": [{"id": 1}], "links": [nxt]}),
    )
    monkeypatch.setattr(
        gfm.session, "get", lambda *a, **k: Resp({"features": [{"id": 2}]})
    )
    items, pages = gfm.search_day(date(2026, 12, 19), None)
    assert [i["id"] for i in items] == [1, 2] and pages == 2


# --- item selection: anomaly only, newest per tile -----------------------------


def _item(id_, tile, when, anomaly):
    return {
        "id": id_,
        "properties": {"Equi7_TileID": tile, "datetime": when,
                       "anomaly_detected": anomaly},
    }


def test_select_anomaly_only(gfm):
    items = [_item("a", "T1", "2026-12-19T01", True), _item("b", "T2", "x", False)]
    assert [i["id"] for i in gfm.select_items(items, True)] == ["a"]
    assert len(gfm.select_items(items, False)) == 2


def test_select_newest_per_tile(gfm):
    items = [
        _item("old", "T1", "2026-12-19T01:00", True),
        _item("new", "T1", "2026-12-19T23:00", True),
    ]
    assert [i["id"] for i in gfm.select_items(items, True)] == ["new"]


def test_select_empty_and_missing_properties(gfm):
    assert gfm.select_items([], True) == []
    assert gfm.select_items([{"id": "n", "bbox": [0, 0, 1, 1]}], True) == []
    assert len(gfm.select_items([{"id": "n", "bbox": [0, 0, 1, 1]}], False)) == 1


# --- antimeridian bbox handling -------------------------------------------------


def test_region_bboxes_simple(gfm):
    assert gfm.region_bboxes([10, 20], [1, 2]) == [(10, 1, 20, 2)]


def test_region_bboxes_split_at_antimeridian(gfm):
    boxes = gfm.region_bboxes([179, -179, 178], [0, 1, 2])
    assert boxes == [(178, 0, 180.0, 2), (-180.0, 0, -179, 2)]


def test_item_bbox_crossing_and_3d(gfm):
    assert gfm.item_bboxes([170, 0, -170, 5]) == [
        (170, 0, 180.0, 5), (-180.0, 0, -170, 5)]
    assert gfm.item_bboxes([1, 2, 0, 3, 4, 9]) == [(1, 2, 3, 4)]


def test_touches(gfm):
    region = {"bboxes": [(0, 0, 10, 10)]}
    assert gfm.touches([5, 5, 20, 20], region)
    assert not gfm.touches([11, 11, 20, 20], region)


# --- people data selection / edge cases ------------------------------------------


def test_load_regions_from_people_dir(gfm, tmp_path):
    (tmp_path / "ABC.json").write_text(
        json.dumps({"regions": [{"region_ids": ["NOPE-1"]}]}), encoding="utf-8")
    (tmp_path / "summary.json").write_text("{}", encoding="utf-8")
    assert gfm.load_regions(tmp_path) == []


def test_load_regions_default_uses_pcodes(gfm):
    regions = gfm.load_regions(None)
    assert regions and all(r["bboxes"] for r in regions)


def test_rate_limit_header_noted(gfm):
    gfm.stats["rate_limit_headers"].clear()
    gfm.note_rate_limit(types.SimpleNamespace(
        headers={"X-RateLimit-Remaining": "5", "Retry-After": "2", "Other": "1"}))
    assert gfm.stats["rate_limit_headers"] == {
        "X-RateLimit-Remaining": "5", "Retry-After": "2"}
    gfm.stats["rate_limit_headers"].clear()
