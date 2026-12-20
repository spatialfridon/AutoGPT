#!/usr/bin/env python3
"""Render pages in a headless browser at phone and desktop width.

Used by the designer agent (design review in .github/workflows/designer-agent.yml)
and to render the design mock-ups in docs/design/mockups/.

Usage:
  python scripts/design-screenshots.py site _site OUT_DIR
      Built site (scripts/build-site.sh _site): map, open alert, filters,
      "Coming soon" panel, a striped country (alerts with no matched region),
      a region with "Also affects" expanded and the About page, at 390x844
      and 1440x900.
  python scripts/design-screenshots.py mockups . OUT_DIR
      The HTML mock-ups and the logo sheet, served from the repository root.

Needs: pip install playwright && python -m playwright install --with-deps chromium
Set CHROMIUM_PATH to use an already installed Chromium. Set MOCKUPS_ONLY to a
name prefix (for example "areas") to render only those mock-ups.
Exits non-zero if a page fails to load or shows a JavaScript error.
"""

import functools
import http.server
import json
import os
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1440, "height": 900}

# Opens a state with the page's own functions (window.capMap) once data is loaded.
SITE_STATES = {
    "map": "",
    "alert": """
        const f = capMap.state.features.filter(x => x.properties.area_shape)
          .sort((a, b) => ['Extreme','Severe','Moderate','Minor','Unknown'].indexOf(a.properties.severity)
                        - ['Extreme','Severe','Moderate','Minor','Unknown'].indexOf(b.properties.severity))[0]
          || capMap.state.features[0];
        if (f) capMap.openAlert(f);
    """,
    "filters": "capMap.openPanel('filters-panel');",
    "coming-soon": "capMap.openSoon();",
    # A country whose alerts match no region: striped fill, pin chip, country panel.
    # Prefer a mid-sized country so the map zooms in far enough to show stripes.
    "striped": """
        const s = capMap.state, flat = g => JSON.stringify(g.coordinates)
          .match(/-?[0-9.]+/g).map(Number);
        const width = cc => { const n = flat(s.admin0[cc].geometry)
          .filter((_, i) => i % 2 === 0); return Math.max(...n) - Math.min(...n); };
        const cs = Object.keys(s.countryAlerts || {})
          .filter(cc => s.countryAlerts[cc].loose && s.admin0[cc])
          .sort((a, b) => (width(a) > 25) - (width(b) > 25)
                        || s.countryAlerts[b].loose - s.countryAlerts[a].loose);
        if (cs.length) capMap.selectPlace(capMap.countryPlace(cs[0]));
    """,
    # A region with an alert that also covers other regions, "Also affects" expanded.
    "also-affects": """
        const s = capMap.state;
        const others = (f, rid) => new Set(s.areas
          .filter(a => a.properties.alert_id === f.properties.id)
          .flatMap(a => a.properties.region_ids || [])
          .filter(r => r !== rid && s.admin1[r])).size;
        const rid = Object.keys(s.regionAlerts || {}).find(r =>
          capMap.regionPlace(r).alerts.some(f => others(f, r) > 0));
        if (rid) {
          const place = capMap.regionPlace(rid);
          capMap.selectPlace(place, place.alerts.find(f => others(f, rid) > 0));
          const b = document.querySelector('.also-btn');
          if (b) b.click();
        }
    """,
}

MOCKUPS = [
    ("main-map", "docs/design/mockups/capf-map.html?view=main"),
    ("open-alert", "docs/design/mockups/capf-map.html?view=alert"),
    ("alert-original-language", "docs/design/mockups/capf-map.html?view=alert-lang"),
    ("country-list", "docs/design/mockups/capf-map.html?view=list"),
    ("filter-panel", "docs/design/mockups/capf-map.html?view=filters"),
    ("coming-soon", "docs/design/mockups/capf-map.html?view=soon"),
    ("empty-area", "docs/design/mockups/capf-map.html?view=empty-area"),
    ("loading", "docs/design/mockups/capf-map.html?view=loading"),
    ("error", "docs/design/mockups/capf-map.html?view=error"),
    ("about", "docs/design/mockups/about.html"),
    ("subscribe-future", "docs/design/mockups/subscribe-future.html"),
    # Alert areas: a click selects a place; region shading replaces count circles.
    ("areas-world", "docs/design/mockups/areas.html?view=world"),
    ("areas-country", "docs/design/mockups/areas.html?view=country"),
    ("areas-one-alert", "docs/design/mockups/areas.html?view=one"),
    ("areas-three-alerts", "docs/design/mockups/areas.html?view=three"),
    ("areas-alert-detail", "docs/design/mockups/areas.html?view=detail"),
    ("areas-other-areas", "docs/design/mockups/areas.html?view=others"),
    ("areas-striped-country", "docs/design/mockups/areas.html?view=striped"),
    ("areas-loading", "docs/design/mockups/areas.html?view=loading"),
]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(root: Path):
    handler = functools.partial(Quiet, directory=str(root))
    server = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


def wait_for_map(page, timeout=45000):
    """Wait until the page's data is loaded and the map has drawn its tiles."""
    page.wait_for_function(
        "() => window.capMap && (capMap.state.ready || document.body.dataset.state === 'error')",
        timeout=timeout,
    )
    page.wait_for_function(
        "() => !capMap.map || capMap.map.loaded()", timeout=timeout, polling=500
    )
    page.wait_for_timeout(1500)


def shoot(browser, url, out, viewport, script=None, is_map=True, errors=None):
    page = browser.new_page(viewport=viewport, device_scale_factor=2)
    page.on("pageerror", lambda e: errors.append(f"{out.name}: {e}"))
    page.goto(url, wait_until="load")
    if is_map:
        try:
            wait_for_map(page)
        except Exception as exc:  # still take the picture: it shows what is wrong
            errors.append(
                f"{out.name}: map did not finish loading ({exc.__class__.__name__})"
            )
        if script:
            page.evaluate(script)
        page.wait_for_timeout(2500)
    else:
        page.wait_for_timeout(1500)
    page.screenshot(path=str(out))
    page.close()


def main() -> int:
    if len(sys.argv) != 4 or sys.argv[1] not in ("site", "mockups"):
        print(__doc__)
        return 2
    mode, root, out_dir = sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3])
    out_dir.mkdir(parents=True, exist_ok=True)
    server, base = serve(root)
    errors: list[str] = []
    shots = []
    launch = {
        "args": [
            "--use-gl=angle",
            "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader",
            "--ignore-gpu-blocklist",
        ],
    }
    if os.environ.get("CHROMIUM_PATH"):
        launch["executable_path"] = os.environ["CHROMIUM_PATH"]
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch)
        for size, viewport in (("phone", PHONE), ("desktop", DESKTOP)):
            if mode == "site":
                for name, script in SITE_STATES.items():
                    out = out_dir / f"{size}-{name}.png"
                    shoot(
                        browser,
                        base + "index.html",
                        out,
                        viewport,
                        script,
                        True,
                        errors,
                    )
                    shots.append(out.name)
                out = out_dir / f"{size}-about.png"
                shoot(browser, base + "about.html", out, viewport, None, False, errors)
                shots.append(out.name)
            else:
                only = os.environ.get("MOCKUPS_ONLY", "")
                for name, path in MOCKUPS:
                    if only and not name.startswith(only):
                        continue
                    out = out_dir / f"{size}-{name}.png"
                    is_map = path.split("?")[0].endswith(
                        ("capf-map.html", "areas.html")
                    )
                    is_map = is_map and "view=loading" not in path
                    shoot(browser, base + path, out, viewport, None, is_map, errors)
                    shots.append(out.name)
        if mode == "mockups" and not os.environ.get("MOCKUPS_ONLY"):
            out = out_dir.parent.parent / "brand" / "logo-sheet.png"
            shoot(
                browser,
                base + "docs/design/brand/logo-sheet.html",
                out,
                DESKTOP,
                None,
                False,
                errors,
            )
            shots.append(str(out))
        browser.close()
    server.shutdown()
    (out_dir / "manifest.json").write_text(
        json.dumps({"shots": shots, "errors": errors}, indent=2)
    )
    for e in errors:
        print("ERROR", e)
    print(f"{len(shots)} screenshots in {out_dir}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
