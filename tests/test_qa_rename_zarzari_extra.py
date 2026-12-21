"""QA: extra checks for the Zarzari rename (AGPT-84)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_social_card_source_and_brand_doc_use_zarzari():
    card = (ROOT / "docs/design/brand/social-card.html").read_text(encoding="utf-8")
    brand = (ROOT / "docs/design/brand.md").read_text(encoding="utf-8")
    assert 'alt="Zarzari"' in card and "capF" not in card
    assert brand.startswith("# Zarzari brand")


def test_social_card_png_is_a_png():
    png = (ROOT / "site/assets/brand/social-card.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n"


def test_brand_file_names_keep_capf_prefix():
    for name in ("capf-logo.svg", "capf-logo-mono.svg", "capf-symbol.svg"):
        assert (ROOT / "site/assets/brand" / name).is_file()


def test_pages_reference_existing_logo_files():
    for page in ("index.html", "about.html"):
        html = (ROOT / "site" / page).read_text(encoding="utf-8")
        assert "assets/brand/capf-logo.svg" in html
