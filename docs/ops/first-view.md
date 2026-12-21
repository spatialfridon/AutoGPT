# First view on a phone

Goal (sprint 5): the first view, the cards with their number, shows in under 3 seconds on a phone.

## How it is measured

`node scripts/measure-first-view.js <built-site-dir> [runs]` (needs Node and Playwright with Chromium).
It serves the built site locally and opens it as a 390 x 844 phone with the CPU slowed 4x. Each
file is delayed by its live gzipped size at 1.6 Mbit/s (slow 4G) plus 150 ms. It prints the time
until the main card shows a number.

Live gzipped sizes, 21 Dec 2026: alerts.geojson 2.5 MB, areas.geojson 2.2 MB,
admin1.geojson 1.3 MB, maplibre-gl.js 274 KB, admin0.geojson 185 KB, situation.json 26 KB.

## Results

| Build | Cards with a number (median) |
|---|---|
| Before (cards waited for alerts, areas and boundaries) | 15.7 s |
| After (situation.json preloaded, cards drawn first) | 2.3 to 2.7 s (single runs 2.2 to 3.4 s) |

The map layers keep loading after the cards and fill in when their files arrive.
