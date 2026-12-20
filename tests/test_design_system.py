"""Checks for the Zarzari design system: tokens, contrast, brand files, honesty."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
TOKENS = (SITE / "tokens.css").read_text(encoding="utf-8")
HTML = (SITE / "index.html").read_text(encoding="utf-8")

COLOUR_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(")
SURFACES = ["--color-bg", "--color-surface-1", "--color-surface-2", "--color-surface-3"]
SEVERITIES = ["extreme", "severe", "moderate", "minor", "unknown"]


def _hex_tokens() -> dict:
    root = TOKENS.split(":root", 1)[1].split("}", 1)[0]
    return dict(re.findall(r"(--(?:color|sev)-[\w-]+):\s*(#[0-9a-fA-F]{6})\s*;", root))


def _luminance(hex_colour: str) -> float:
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def _contrast(a: str, b: str) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize(
    "path", ["style.css", "about.css", "app.js", "about.js"], ids=str
)
def test_no_hard_coded_colours_outside_tokens(path):
    text = (SITE / path).read_text(encoding="utf-8")
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    assert not COLOUR_LITERAL.search(text), COLOUR_LITERAL.search(text).group(0)


def test_dark_theme_first():
    t = _hex_tokens()
    assert _luminance(t["--color-bg"]) < 0.02
    assert t["--color-bg"].lower() != "#000000"
    assert _luminance(t["--color-text"]) > 0.7


@pytest.mark.parametrize("surface", SURFACES)
def test_text_contrast_meets_aa(surface):
    t = _hex_tokens()
    for fg in ("--color-text", "--color-text-muted"):
        assert _contrast(t[fg], t[surface]) >= 4.5, (fg, surface)


@pytest.mark.parametrize("surface", SURFACES)
def test_ui_colours_meet_3_to_1(surface):
    t = _hex_tokens()
    names = ["--color-accent", "--color-border-strong", "--color-good"]
    names += ["--color-warning", "--color-critical"]
    names += [f"--sev-{s}" for s in SEVERITIES]
    for fg in names:
        assert _contrast(t[fg], t[surface]) >= 3, (fg, surface)


def test_text_on_accent_and_severity_badges_meets_aa():
    t = _hex_tokens()
    assert _contrast(t["--color-text-on-accent"], t["--color-accent"]) >= 4.5
    for s in SEVERITIES:
        assert _contrast(t["--color-text-on-severity"], t[f"--sev-{s}"]) >= 4.5


def test_accent_is_separate_from_severity_colours():
    t = _hex_tokens()
    sev = {t[f"--sev-{s}"].lower() for s in SEVERITIES}
    assert t["--color-accent"].lower() not in sev


def test_reduced_motion_respected():
    assert "prefers-reduced-motion: reduce" in TOKENS
    assert "--touch-target: 44px" in TOKENS


@pytest.mark.parametrize(
    "name",
    [
        "zarzari-logo.svg",
        "zarzari-logo-mono.svg",
        "zarzari-symbol.svg",
        "zarzari-symbol-mono.svg",
        "zarzari-symbol-small.svg",
        "social-card.png",
    ],
)
def test_brand_files_exist(name):
    assert (SITE / "assets" / "brand" / name).is_file()


def test_logo_is_vector_drawn_in_code():
    for svg in (SITE / "assets" / "brand").glob("*.svg"):
        text = svg.read_text()
        assert text.lstrip().startswith("<svg")
        assert "<image" not in text and "base64" not in text
    assert 'rel="icon" href="favicon.svg"' in HTML


def test_one_open_icon_set_with_licence():
    assert "Lucide" in (SITE / "assets" / "icons" / "LICENSE").read_text()
    sprite = (SITE / "assets" / "icons" / "sprite.svg").read_text()
    for used in set(re.findall(r"sprite\.svg#(i-[\w-]+)", HTML)):
        assert f'id="{used}"' in sprite, used


def test_coming_soon_panel_collects_nothing():
    panel = HTML.split('id="soon-panel"', 1)[1].split("</aside>", 1)[0]
    assert "Coming soon" in panel
    assert "Alert subscriptions are not active yet." in panel
    assert "This map does not send you warnings." in panel
    for tag in ("<input", "<form", "<select", "<textarea"):
        assert tag not in panel
    assert "subscribed" not in panel.lower()


def test_design_docs_exist():
    design = ROOT / "docs" / "design"
    for name in ("system.md", "brand.md", "capf-map.md", "handoff.md"):
        assert (design / name).is_file(), name
    assert (design / "mockups" / "capf-map.html").is_file()


def test_alert_area_design_is_specified_and_handed_off():
    design = ROOT / "docs" / "design"
    spec = (design / "capf-map.md").read_text(encoding="utf-8")
    assert "## Alert areas: places, not alerts" in spec
    assert "no glow, blur, heat gradient" in spec
    handoff = (design / "handoff.md").read_text(encoding="utf-8")
    section = handoff.split("## Data requirements for alert areas", 1)[1]
    for n in range(1, 6):
        assert f"\n{n}. **" in section, n
    assert (design / "mockups" / "areas.html").is_file()


def test_region_shading_tokens_exist():
    for name in (
        "--map-zoom-regions",
        "--map-region-fill-opacity",
        "--map-country-fill-opacity",
        "--map-related-fill-opacity",
        "--map-stripe-opacity",
        "--map-line-matched-dash",
        "--map-line-place-selected",
    ):
        assert name + ":" in TOKENS, name


def test_map_framing_sizes_come_from_tokens():
    js = (SITE / "app.js").read_text(encoding="utf-8")
    # fitBounds paddings and panel offsets are read from tokens.css.
    assert not re.search(r"padding:\s*\d", js)
    assert not re.search(r"\b(top|bottom|left|right):\s*\d", js)
    tokens = (SITE / "tokens.css").read_text(encoding="utf-8")
    for name in ("gap", "top", "bottom", "search", "list"):
        assert f"--map-fit-{name}:" in tokens
