"""Zarzari logo concepts (docs only): three concepts, each complete; the site keeps its mark."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "docs" / "design" / "brand"
SLUGS = ["a-bell", "b-zigzag", "c-globe"]
PARTS = ["logo", "logo-mono", "symbol", "symbol-mono"]


def test_each_concept_has_logo_mono_and_symbol_files():
    for slug in SLUGS:
        for part in PARTS:
            svg = (BRAND / "concepts" / f"zarzari-{slug}-{part}.svg").read_text()
            assert svg.startswith("<svg") and 'aria-label="Zarzari"' in svg
            assert "Not the mark of any warning authority" in svg


def test_mono_files_use_one_colour():
    for slug in SLUGS:
        for part in ("logo-mono", "symbol-mono"):
            svg = (BRAND / "concepts" / f"zarzari-{slug}-{part}.svg").read_text()
            assert "#" not in svg.replace("#0f1318", ""), f"{slug}-{part}"


def test_preview_page_shows_all_three_and_is_rendered():
    page = (BRAND / "zarzari-concepts.html").read_text()
    for title in ("A. Bell", "B. Zigzag pulse", "C. Globe and pin"):
        assert title in page
    assert (BRAND / "zarzari-concepts.png").stat().st_size > 10_000


def test_site_keeps_the_current_mark_until_one_is_chosen():
    index = (ROOT / "site" / "index.html").read_text()
    assert "assets/brand/capf-logo.svg" in index
    assert "concepts" not in index
