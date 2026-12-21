"""Static checks of the capF map page (no browser, no network).

Originally AGPT-31 (Leaflet map); rewritten for the capF redesign (MapLibre GL,
OpenFreeMap dark basemap, design tokens).
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
HTML = (SITE / "index.html").read_text(encoding="utf-8")
JS = (SITE / "app.js").read_text(encoding="utf-8")
CSS = (SITE / "style.css").read_text(encoding="utf-8")
ABOUT = (SITE / "about.html").read_text(encoding="utf-8")


def test_static_pages_with_local_assets():
    for page in (HTML, ABOUT):
        for ref in re.findall(
            r'(?:src|href)="([^"]+\.(?:js|css|svg))(?:#[^"]*)?"', page
        ):
            assert not ref.startswith("http"), ref
            assert (SITE / ref).is_file(), ref


def test_open_map_library_with_licence():
    assert (SITE / "vendor/maplibre/maplibre-gl.js").is_file()
    assert (SITE / "vendor/maplibre/maplibre-gl.css").is_file()
    assert "BSD-3-Clause" in (SITE / "vendor/maplibre/LICENSE.txt").read_text()
    assert not (SITE / "vendor/leaflet").exists()


def test_free_dark_basemap_with_english_labels_and_no_keys():
    assert "https://tiles.openfreemap.org/styles/dark" in JS
    assert '"name:en"' in JS
    # Fallback raster basemap keeps its attribution.
    assert "tile.openstreetmap.org/{z}/{x}/{y}.png" in JS
    assert "openstreetmap.org/copyright" in JS
    for word in ("apikey", "api_key", "access_token", "accesstoken", "mapbox", "key="):
        assert word not in (HTML + JS).lower(), word


def test_severity_scale_with_icons_and_legend():
    for sev in ("Extreme", "Severe", "Moderate", "Minor", "Unknown"):
        assert sev in JS
        assert f"sev-{sev}" in HTML
    assert 'id="legend"' in HTML
    assert 'id="legend-toggle"' in HTML


def test_filters_for_severity_hazard_and_country():
    for fid in ("f-severity", "f-event", "f-country"):
        assert f'id="{fid}"' in HTML
        assert f'"{fid}' in JS


def test_detail_panel_has_authority_times_and_official_link():
    for text in (
        "Issued by",
        "Official alert (original message)",
        "Urgency",
        "Certainty",
        "Expires",
    ):
        assert text in JS
    assert "p.authority" in JS
    assert "p.link" in JS
    assert 'id="detail-panel"' in HTML


def test_header_counts_alerts_countries_and_freshness():
    assert 'id="summary"' in HTML
    for fid in ("s-alerts", "s-countries", "s-fresh"):
        assert f'id="{fid}"' in HTML


def test_search_and_locate_controls():
    assert 'id="search-input"' in HTML
    assert "accept-language=en" in JS
    assert 'id="locate"' in HTML
    assert "navigator.geolocation" in JS


def test_designed_empty_state_text():
    assert "No active alerts in this area." in JS


def test_page_works_on_a_phone():
    assert 'name="viewport"' in HTML and "width=device-width" in HTML
    assert "@media (max-width" in CSS
    assert 'class="phone-bar' in HTML


def test_trust_line_and_about_page():
    line = (
        "Zarzari combines official warnings with automatic and model-based "
        "signals. Every item shows its source. Always check the official "
        "source before acting."
    )
    assert line in HTML
    assert 'href="about.html"' in HTML
    assert "alert-hub.org" in ABOUT
    assert "alertingauthority.wmo.int" in ABOUT


def test_untrusted_alert_text_is_escaped():
    assert "function esc(" in JS
    assert "function safeUrl(" in JS
    # Every alert field put into HTML goes through esc() or a safe formatter.
    for field in re.findall(r"\+\s*p\.(\w+)\s*\+", JS):
        raise AssertionError(f"unescaped field p.{field}")


def test_page_reads_generated_data_files():
    assert "data/alerts.geojson" in JS
    assert "data/status.json" in JS


def test_region_boundaries_are_static_files_with_credit():
    import json

    admin1 = json.loads((SITE / "boundaries/admin1.geojson").read_text())
    admin0 = json.loads((SITE / "boundaries/admin0.geojson").read_text())
    assert len(admin1["features"]) > 4000 and len(admin0["features"]) > 150
    assert set(admin1["features"][0]["properties"]) >= {"id", "cc", "name"}
    # Kept small enough for a phone: the region file is under 6 MB raw.
    assert (SITE / "boundaries/admin1.geojson").stat().st_size < 6_000_000
    assert "boundaries/admin1.geojson" in JS and "boundaries/admin0.geojson" in JS
    assert "Natural Earth" in JS and "Natural Earth" in ABOUT


def test_places_not_alerts_are_selected():
    assert "data/areas.geojson" in JS
    assert 'id="places-toggle"' in HTML
    assert 'id="hover-label"' in HTML
    assert 'class="panel-trust"' in HTML
    for name in ("selectPlace", "regionPlace", "countryPlace", "placesInView"):
        assert name in JS
    # No numbered severity circles any more; counts are neutral chips.
    assert "count-chip" in JS
    assert "Escape" in JS
