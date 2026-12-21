"""QA for AGPT-88: the chosen bell logo (concept A) is on the site."""

import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BRAND = ROOT / "site" / "assets" / "brand"
FAVICON = ROOT / "site" / "favicon.svg"
NAMES = [
    "capf-logo.svg",
    "capf-logo-mono.svg",
    "capf-symbol.svg",
    "capf-symbol-mono.svg",
    "capf-symbol-small.svg",
]
BELL = "M14 33 V23 A10 10 0 0 1 34 23 V33 L37 37 H11 Z"


def _svg(name):
    return (BRAND / name).read_text(encoding="utf-8")


def test_file_names_unchanged_and_pages_reference_them():
    for n in NAMES:
        assert (BRAND / n).is_file(), n
    for page in ("index.html", "about.html"):
        html = (ROOT / "site" / page).read_text(encoding="utf-8")
        assert "capf-logo.svg" in html, page
        assert 'width="111" height="28"' in html, page


def test_all_logo_svgs_are_well_formed_and_safe():
    for f in [BRAND / n for n in NAMES] + [FAVICON]:
        text = f.read_text(encoding="utf-8")
        ET.fromstring(text)
        assert "<script" not in text, f.name
        assert "http://" not in text.replace("http://www.w3.org/2000/svg", ""), f.name
        assert "capf-clip" not in text and "clipPath" not in text, f.name


def test_full_logos_have_bell_arcs_clapper_and_wordmark_dot():
    for n in ("capf-logo.svg", "capf-logo-mono.svg"):
        svg = _svg(n)
        assert BELL in svg, n
        assert svg.count("A13 13") == 2, n  # two sound arcs
        assert 'cx="24" cy="42" r="3"' in svg, n  # clapper
        assert 'cx="184" cy="10.5"' in svg, n  # dot on the i


def test_colour_logo_uses_teal_accent_mono_uses_current_colour():
    colour = _svg("capf-logo.svg")
    assert "#3ccfbf" in colour and "#e6e9ed" in colour
    for n in ("capf-logo-mono.svg", "capf-symbol-mono.svg"):
        svg = _svg(n)
        assert "currentColor" in svg, n
        assert "#3ccfbf" not in svg, n


def test_small_symbol_and_favicon_use_thicker_strokes_and_no_hanger():
    for text in (_svg("capf-symbol-small.svg"), FAVICON.read_text(encoding="utf-8")):
        assert 'stroke-width="5"' in text
        assert 'stroke-width="4"' in text
        assert "M24 9 V13" not in text  # hanger dropped
    assert "M24 9 V13" in _svg("capf-symbol.svg")


def test_favicon_has_dark_tile_and_viewbox():
    text = FAVICON.read_text(encoding="utf-8")
    assert 'viewBox="0 0 48 48"' in text and "#151a21" in text


def test_social_card_is_1200x630_png():
    data = (BRAND / "social-card.png").read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", data[16:24])
    assert (w, h) == (1200, 630)


def test_social_card_source_and_logo_sheet_show_the_bell():
    d = ROOT / "docs" / "design" / "brand"
    assert "V23 A10" in (d / "social-card.html").read_text(encoding="utf-8")
    sheet = (d / "logo-sheet.html").read_text(encoding="utf-8")
    assert "bell" in sheet and "ring (the world)" not in sheet
    assert "assets/brand/capf-logo.svg" in sheet  # the sheet shows the real files
    assert (d / "logo-sheet.png").stat().st_size > 1000


def test_brand_guide_describes_bell_and_has_no_old_name_options():
    md = (ROOT / "docs" / "design" / "brand.md").read_text(encoding="utf-8")
    assert "bell" in md.lower()
    assert "Zarzari is not an alerting authority" in md
    assert "capF is not an alerting authority" not in md
    for old in ("Alertscope", "Warnmap", "CAP Atlas", "provisional"):
        assert old not in md, old
    assert len(re.findall(r"^## Name\b", md, re.M)) <= 1
