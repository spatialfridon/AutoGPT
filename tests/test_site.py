"""AGPT-31: static checks of the map page (no browser, no network)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
HTML = (SITE / "index.html").read_text(encoding="utf-8")
JS = (SITE / "app.js").read_text(encoding="utf-8")
CSS = (SITE / "style.css").read_text(encoding="utf-8")


def test_one_static_page_with_local_assets():
    assert (SITE / "index.html").is_file()
    for ref in re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', HTML):
        assert not ref.startswith("http"), ref
        assert (SITE / ref).is_file(), ref


def test_open_map_library_with_licence():
    assert (SITE / "vendor/leaflet/leaflet.js").is_file()
    assert "BSD 2-Clause" in (SITE / "vendor/leaflet/LICENSE").read_text()


def test_openstreetmap_tiles_with_attribution_and_no_keys():
    assert "tile.openstreetmap.org/{z}/{x}/{y}.png" in JS
    assert "openstreetmap.org/copyright" in JS
    for word in (
        "apikey",
        "api_key",
        "access_token",
        "accessToken",
        "mapbox",
        "google",
    ):
        assert word.lower() not in (HTML + JS).lower(), word


def test_areas_coloured_by_severity():
    for sev in ("Extreme", "Severe", "Moderate", "Minor", "Unknown"):
        assert re.search(sev + r'\s*:\s*"#[0-9a-f]{6}"', JS), sev
        assert f"sev-{sev}" in HTML


def test_filters_for_severity_hazard_and_country():
    for fid in ("f-severity", "f-event", "f-country"):
        assert f'id="{fid}"' in HTML
        assert f'"{fid}"' in JS


def test_popup_has_details_authority_and_official_link():
    for text in (
        "Issued by",
        "Official alert",
        "Severity",
        "Urgency",
        "Certainty",
        "Expires",
    ):
        assert text in JS
    assert "p.authority" in JS
    assert "p.link" in JS


def test_header_line_counts_alerts_countries_and_update_time():
    assert 'id="summary"' in HTML
    assert "countr" in JS and "last update" in JS


def test_page_works_on_a_phone():
    assert 'name="viewport"' in HTML and "width=device-width" in HTML
    assert "@media (max-width" in CSS


def test_not_official_notice_and_source_links_visible():
    assert "Not an official warning service" in HTML
    assert "alert-hub.org" in HTML
    assert "alertingauthority.wmo.int" in HTML
    assert 'id="show-sources"' in HTML


def test_untrusted_alert_text_is_escaped():
    assert "function esc(" in JS
    assert "function safeUrl(" in JS
    # Every alert field put into HTML goes through esc() or a safe formatter.
    for field in re.findall(r"\+\s*p\.(\w+)\s*\+", JS):
        raise AssertionError(f"unescaped field p.{field}")


def test_page_reads_generated_data_files():
    assert "data/alerts.geojson" in JS
    assert "data/status.json" in JS
