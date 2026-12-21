# Zarzari: CAP alert map

Zarzari (formerly capF) is a simple public web map that combines official warnings
(CAP, Common Alerting Protocol, alerts issued worldwide in the last 24 hours) with
automatic and model-based signals. Every item shows its source.

**Map: https://spatialfridon.github.io/AutoGPT/**

It is a static site. Every 30 minutes a GitHub workflow reads the list of
official CAP feeds, fetches them, keeps the alerts sent in the last 24 hours
that have not expired, writes one GeoJSON file and publishes the page with
GitHub Pages. There is no server, no database and no API key.

> **Zarzari combines official warnings with automatic and model-based signals.
> Every item shows its source. Always check the official source before acting.**
> Zarzari is not an official warning service and can be late, incomplete or wrong.

## Where the data comes from

- **Which feeds:** the public-domain source list of
  [Alert-Hub.org](https://www.alert-hub.org/)
  (`https://alert-hub-sources.s3.amazonaws.com/json`). It lists the CAP feeds
  of alerting authorities registered with the
  [WMO Register of Alerting Authorities](https://alertingauthority.wmo.int/).
  Only entries marked official and operating are used (about 226 feeds from
  about 150 countries).
- **The alerts:** each authority's own CAP feed, or Alert-Hub.org's public
  mirror of it. Every alert on the map names its issuing authority and links to
  the original CAP message.
- **How we chose this:** see [docs/research/cap-landscape.md](docs/research/cap-landscape.md).

## What is on the map

- Each alert is drawn as its area (CAP polygon or circle), coloured by
  severity: Extreme, Severe, Moderate, Minor, Unknown.
- Alerts that name their area only by code or text are counted on one marker
  per country, at the country's centre.
- Filters: severity, hazard type (the CAP `event`) and country. Place search
  and "locate me" (asks the browser first).
- Clicking an alert opens one detail panel (a bottom sheet on a phone): hazard,
  severity, urgency, certainty, issue and expiry time in the visitor's local
  time, area, issuing authority and links to the original.
- The header shows the number of active alerts, the number of countries and how
  fresh the data is. The "About and sources" page lists every feed and whether
  it worked at the last update (`data/status.json`).
- Design: dark theme, design tokens in `site/tokens.css`, spec and mock-ups in
  `docs/design/`.

## Limits

- Countries with no CAP feed in the source list are simply empty.
- A feed that is down or unreadable at update time shows no alerts until the
  next successful update; it is listed as failed in `data/status.json`. Each
  feed is tried three times before it counts as failed. A few official feeds
  (India, the Philippines, Viet Nam) cannot be reached from GitHub's machines;
  see `docs/research/cap-landscape.md`.
- Only `Actual`, `Public` alerts are shown. Test messages, cancellations and
  alerts replaced by a later update are left out. When an authority publishes
  the same alert in several languages, the English copy is shown.
- Alerts without an expiry time are shown until 24 hours after they were sent.
- Alerts without an area shape are not resolved to region outlines yet.
- Background data (below) is collected but not shown on the map yet. People
  figures from HDX HAPI can be a year old; IDMC figures are preliminary; GDACS
  alerts are automatic and not official warnings.

## Background data (not on the map yet)

Collected so a later page can show who is affected. Each record keeps its
source and data date, and every source is listed in `data/status.json`. Terms
and decisions per source: [docs/research/data-sources.md](docs/research/data-sources.md).

| File in `data/` | Source | Updated |
| --- | --- | --- |
| `people/<ISO3>.json`, `people/summary.json` | [HDX HAPI](https://hapi.humdata.org/): population, people in need, IPC food security per region | Weekly |
| `people/idmc.json` | [IDMC](https://www.internal-displacement.org/) via HDX: displacement events, last 180 days | Weekly |
| `people/glide.json` | [GLIDE](https://www.glidenumber.net/) (ADRC): disaster numbers, last 90 days | Off until ADRC replies (no file published) |
| `gdacs.geojson` | [GDACS](https://www.gdacs.org/): automatic disaster alerts | Every build |

Regions get P-codes from the HDX global P-code list (CC BY-IGO), in
`cap_alerts/admin1_pcodes.json`.

## Run it yourself

```sh
pip install -r requirements-dev.txt   # Python 3.12
./run-tests.sh                        # all tests, no network needed
scripts/build-site.sh _site           # fetch live feeds and build the page
python -m http.server -d _site 8000   # open http://localhost:8000
```

`python -m cap_alerts.fetch --out data` only writes the data files:
`data/alerts.geojson` (one feature per alert), `data/areas.geojson` (one
feature per CAP area, with how it was placed: outline, code, name or none),
`data/regions.json` (highest severity and alert count per region and country)
and `data/status.json`. Use `--sources FILE` to read a saved source list.

How the site is built, published and rolled back:
[docs/ops/DEPLOYMENT.md](docs/ops/DEPLOYMENT.md).

## Layout

| Path | What it is |
| --- | --- |
| `cap_alerts/` | Alert fetcher (Python) |
| `site/` | The static map page (HTML, CSS, JavaScript, vendored Leaflet) |
| `scripts/build-site.sh` | Builds the page and data into one folder |
| `tests/` | All tests, including the checks of the agent pipeline |
| `run-tests.sh` | The test command used by people, agents and CI |
| `.github/workflows/` | `pages` (build and publish), `tests`, and the agent workflows (developer, reviewer, QA, DevOps, Jira sync, owner approval) |
| `docs/design/` | Design system, brand guide, page specs, mock-ups (UI/UX designer agent) |
| `.claude/`, `CLAUDE.md`, `docs/agents/` | Agent definitions, skills and rules |

## Branches

- `develop` is staging. Every change reaches it through a pull request that
  passes `tests`, `build-site`, review and QA.
- `master` is production: what is on `master` is what GitHub Pages publishes.
  Only the owner merges release pull requests from `develop` into `master`.

## Licence and credits

- Code: MIT, see [LICENSE](LICENSE).
- Alerts: published by each issuing authority; the map shows them unchanged
  and links to the original.
- Source list: [Alert-Hub.org](https://www.alert-hub.org/) (public domain).
- Background data: HDX HAPI (licence per dataset, recorded with each figure),
  IDMC (CC BY 3.0 IGO), GDACS (European Commission JRC, disclaimer), GLIDE
  (GLIDEnumber, ADRC), HDX P-codes (CC BY-IGO).
- Map: [MapLibre GL JS](https://maplibre.org/) (BSD-3-Clause, in `site/vendor/maplibre`)
  with the free [OpenFreeMap](https://openfreemap.org/) "dark" basemap
  (© OpenMapTiles, data © OpenStreetMap contributors). If it cannot load, the
  page falls back to [OpenStreetMap](https://www.openstreetmap.org/copyright)
  tiles (OSM tile usage policy).
- Place search: [Nominatim](https://nominatim.org/) (OpenStreetMap), one request
  per search, English results.
- Icons: [Lucide](https://lucide.dev/) (ISC), in `site/assets/icons`.
- CAP parsing: [capparselib](https://pypi.org/project/capparselib/) (MPL 1.1),
  feeds: [feedparser](https://pypi.org/project/feedparser/) (BSD-2-Clause).
- Country centre points and region borders:
  [Natural Earth](https://www.naturalearthdata.com/) (public domain), in
  `cap_alerts/country_points.json`, `cap_alerts/admin1_index.json` and
  `site/boundaries/` (made by `python -m cap_alerts.build_boundaries`).

This repository started as a fork of
[Significant-Gravitas/AutoGPT](https://github.com/Significant-Gravitas/AutoGPT)
used to build an agent pipeline; the AutoGPT code was removed and remains in
the git history and in tag `archive/upstream-2023-10`.
