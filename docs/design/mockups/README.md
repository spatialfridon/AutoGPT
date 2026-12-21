# capF mock-ups

Real HTML and CSS pages. They load the real `site/tokens.css`, `site/style.css`,
icons, logo and `site/app.js` through `<base href="../../../site/">`, and run
on invented **sample data** (`sample-data.js`), marked on every screen with the
ribbon "Mock-up · sample data, not real alerts".

| Page | What it shows |
|---|---|
| `capf-map.html?view=main` | Main map |
| `capf-map.html?view=alert` | An open alert (Extreme) |
| `capf-map.html?view=alert-lang` | An alert in its original language, with the language tag |
| `capf-map.html?view=list` | Alerts without an area shape, listed for one country |
| `capf-map.html?view=filters` | Filter panel with two severities on |
| `capf-map.html?view=soon` | "Get alerts for my city": the honest "Coming soon" panel |
| `capf-map.html?view=empty-area` | "No active alerts in this area." |
| `capf-map.html?view=loading` / `?view=error` | Loading and error states |
| `about.html` | About and sources page (sample feed list) |
| `subscribe-future.html` | Future subscription design, labelled not live |
| `../brand/logo-sheet.html` | Logo sheet |
| `areas.html?view=world` | Alert areas (AGPT-41): world view, one colour per country by its most severe alert |
| `areas.html?view=country` | Same countries zoomed in: regions, dashed matched borders, striped country, counts, hover label |
| `areas.html?view=one` / `?view=three` | A selected place with one alert / with three alerts |
| `areas.html?view=detail` / `?view=others` | One alert for that place / with "Also affects 15 other areas" expanded |
| `areas.html?view=striped` | A country whose alerts give no matchable area |
| `areas.html?view=loading` | Loading |

| `AGPT-97/screen.html?view=desktop` | Finished screen (AGPT-97): cards, countries line, sources panel, map. Other views: `hazard`, `countries`, `place`, `share`, `loading`, `phone-collapsed`, `phone-sources`; open at 390 px for phone |
| `AGPT-97/cards.html` | Finished screen: every state of the main card, hazard cards and countries line |

The AGPT-97 pages draw an offline SVG map from `boundaries-sample.js` (no
basemap, no network) and run `AGPT-97/mock97.js`.

`areas.html` runs `areas-mock.js` (a reference implementation of the new
behaviour, not `site/app.js`) on its own sample alerts and Natural Earth
boundaries (`boundaries-sample.js`, public domain, simplified).

## Screenshots

`screenshots/` holds every page at phone (390 × 844) and desktop (1440 × 900)
width, at 2× pixel density. Re-render them from the repository root:

```
pip install playwright && python -m playwright install --with-deps chromium
python scripts/design-screenshots.py mockups . docs/design/mockups/screenshots
MOCKUPS_ONLY=areas python scripts/design-screenshots.py mockups . docs/design/mockups/screenshots
```

The basemap comes from tiles.openfreemap.org, so rendering needs internet access.
