# First view on a phone

Goal (sprint 5): the first view, the cards with their number, shows in under 3 seconds on a phone.

## How it is measured

`node scripts/measure-first-view.js <built-site-dir> [runs]`. It is a Node script because it drives
Playwright. Playwright is not a project dependency; install it where you run this:
`npm i playwright && npx playwright install chromium`. Set `PORT` to use another port than 8799.

The script waits for the main card (`#main-card`, `aria-busy="false"`), so it needs a build that has
the cards and the cards-first loading (the phone-speed pull request); on an older build it times out.
It serves the built site locally and opens it as a 390 x 844 phone with the CPU slowed 4x. Each
file is delayed by its live gzipped size at 1.6 Mbit/s (slow 4G) plus 150 ms. It prints the time
until the main card shows a number.

Live gzipped sizes, 21 Dec 2026: alerts.geojson 2.5 MB, areas.geojson 2.2 MB,
admin1.geojson 1.3 MB, maplibre-gl.js 274 KB, admin0.geojson 185 KB, situation.json 26 KB.

## Results

| Build | Cards with a number (median) |
|---|---|
| Before (cards waited for alerts, areas and boundaries) | 15.7 s |
| After (situation.json preloaded, cards drawn first) | 2.3 to 2.7 s (median of 3 and of 4 runs, two sessions; single runs 2.2 to 3.4 s) |

Measured on 21 Dec 2026 with sample data: before = branch claude/share-link at 9a92970, after = branch claude/fast-phone at 2989353 (the phone-speed pull request). The map layers keep loading after the cards and fill in when their files arrive.
