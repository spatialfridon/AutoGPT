"""The tool is called Zarzari (renamed from capF): no visible capF left on the site."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
VISIBLE = ["index.html", "about.html", "app.js", "about.js"]


def test_no_capf_left_in_site_pages_and_scripts():
    for name in VISIBLE:
        text = (SITE / name).read_text(encoding="utf-8")
        assert "capF" not in text, name


def test_page_titles_and_logo_alt_say_zarzari():
    index = (SITE / "index.html").read_text(encoding="utf-8")
    about = (SITE / "about.html").read_text(encoding="utf-8")
    assert "<title>Zarzari: official alerts worldwide, last 24 hours</title>" in index
    assert 'content="Zarzari: official alerts worldwide, last 24 hours"' in index
    assert "<title>About and sources · Zarzari</title>" in about
    for page in (index, about):
        assert 'alt="Zarzari" width="111" height="28"' in page


def test_logo_files_are_labelled_zarzari():
    files = list((SITE / "assets" / "brand").glob("*.svg")) + [SITE / "favicon.svg"]
    for f in files:
        svg = f.read_text(encoding="utf-8")
        assert 'aria-label="Zarzari"' in svg and "<title>Zarzari</title>" in svg, f.name


def test_wordmark_is_wider_for_zarzari_and_shows_the_chosen_bell():
    for name in ("capf-logo.svg", "capf-logo-mono.svg"):
        svg = (SITE / "assets" / "brand" / name).read_text(encoding="utf-8")
        assert 'viewBox="0 0 190 48"' in svg
        assert "capf-clip" not in svg  # the ripple mark is gone
        assert "M14 33 V23 A10 10 0 0 1 34 23 V33 L37 37 H11 Z" in svg  # the bell
        # seven letters: z a r z a r i (two "a" bowls drawn as circles of r=9)
        assert len(re.findall(r'<circle cx="[\d.]+" cy="28" r="9"/>', svg)) == 2


def test_internal_names_unchanged():
    app = (SITE / "app.js").read_text(encoding="utf-8")
    assert "window.CAPF_CONFIG" in app and '"capf-legend"' in app


def test_readme_uses_zarzari():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.startswith("# Zarzari: CAP alert map")
    assert "Zarzari (formerly capF)" in readme
    assert readme.count("capF") == 1


def test_bell_is_used_for_the_symbol_and_tab_icon():
    for f in ("capf-symbol.svg", "capf-symbol-mono.svg", "capf-symbol-small.svg"):
        svg = (SITE / "assets" / "brand" / f).read_text(encoding="utf-8")
        assert "V23 A10 10 0 0 1 34 23" in svg, f
    favicon = (SITE / "favicon.svg").read_text(encoding="utf-8")
    assert "V23 A10 10 0 0 1 34 23" in favicon and 'rx="11"' in favicon
