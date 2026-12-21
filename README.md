# Zarzari: CAP alert map

Zarzari combines official warnings with automatic and model-based signals.
Every item shows its source. Always check the official source before acting.

**Map: https://spatialfridon.github.io/AutoGPT/**

## What it is

Zarzari is a free public web map of hazards and the people they may affect,
worldwide. It shows:

- **Official warnings:** CAP (Common Alerting Protocol) alerts issued by
  national alerting authorities in the last 24 hours that have not expired.
- **Automatic signals:** GDACS disaster alerts, USGS earthquakes and NASA EONET
  storms and volcanoes.
- **Model-based signals:** river flood forecasts from GloFAS via Open-Meteo.
- **People:** population, people in need, IPC food security (HDX HAPI) and
  displacement (IDMC) per region.

Every item names its source and links to it, and every official alert links
to the authority's original message. Zarzari is not an official warning
service and can be late, incomplete or wrong. It sends no notifications.

It is a static site: no server, no database, no paid service. The main build
needs no key or account; three optional secrets add more data (see
[Optional secrets](#optional-secrets)).

## How it works

GitHub Actions builds the data, GitHub Pages serves the page.

| Workflow | When | What it does |
| --- | --- | --- |
| `pages` | Every 30 minutes, on every push to `master`, by hand | Reads the CAP source list, fetches every feed plus GDACS, USGS and EONET, copies in the newest people and flood artifacts, writes `data/` and publishes `site/` with GitHub Pages. On pull requests it only builds (a preview). |
| `flood-data` | Twice a day | Reads river discharge forecasts from the Open-Meteo Flood API and keeps them as the `flood-data` artifact. |
| `people-data` | Weekly (Monday) | Reads HDX HAPI and IDMC people figures and keeps them as the `people-data` artifact. |
| `tests` | Every pull request | Runs `./run-tests.sh`. |

The other workflows (developer, reviewer, QA, DevOps, Jira sync, owner
approval, design) run the agent pipeline used to build Zarzari. A copy does
not need them.

Files written to `data/` by the build (never committed):

| File | What it holds |
| --- | --- |
| `alerts.geojson` | One feature per official CAP alert |
| `areas.geojson` | One feature per CAP area, with how it was placed (outline, code, name or none) |
| `regions.json` | Highest severity and alert count per region and country |
| `gdacs.geojson`, `earthquakes.json`, `eonet.json` | Automatic signals (GDACS, USGS, NASA EONET) |
| `flood_signals.json` | River flood signals (copied from the `flood-data` artifact) |
| `situation.json` | Hazards and people joined per region, with the counting rules |
| `status.json` | Build time, every source with its state, record count and data date, every CAP feed and whether it worked |

### Background data (people)

Each record keeps its source and data date. Terms and decisions per source:
[docs/research/data-sources.md](docs/research/data-sources.md).

| File in `data/` | Source | Updated |
| --- | --- | --- |
| `people/<ISO3>.json`, `people/summary.json` | [HDX HAPI](https://hapi.humdata.org/): population, people in need, IPC food security per region | Weekly |
| `people/idmc.json` | [IDMC](https://www.internal-displacement.org/) via HDX: displacement events, last 180 days | Weekly |
| `people/glide.json` | [GLIDE](https://www.glidenumber.net/) (ADRC): disaster numbers, last 90 days | Off until ADRC replies (no file published) |
| `gdacs.geojson` | [GDACS](https://www.gdacs.org/): automatic disaster alerts | Every build |

Regions get P-codes from the HDX global P-code list (CC BY-IGO), in
`cap_alerts/admin1_pcodes.json`.

### Layout

| Path | What it is |
| --- | --- |
| `cap_alerts/` | The data builder (Python 3.12) |
| `site/` | The static page (HTML, CSS, JavaScript, vendored MapLibre GL JS) |
| `scripts/` | Build and artifact scripts used by the workflows |
| `tests/` | All tests (pytest, no network) |
| `docs/` | Research, design, specs and operations notes |

## Run it locally

```sh
pip install -r requirements-dev.txt   # Python 3.12, first time only
./run-tests.sh                        # all tests, no network needed
scripts/build-site.sh _site           # copy site/ and fetch live data into _site/data/
python -m http.server -d _site 8000   # open http://localhost:8000
```

`python -m cap_alerts.fetch --out data` only writes the data files. Use
`--sources FILE` to read a saved CAP source list. A local build has no people
or flood data unless you run `python -m cap_alerts.people --out people` (needs
`HAPI_APP_IDENTIFIER`) or `python -m cap_alerts.flood --out flood` yourself;
`data/status.json` and `data/situation.json` then list those sources as not
available.

## Copy and publish on your own GitHub Pages

1. Fork or copy this repository on GitHub.
2. Settings → Pages → Source: **GitHub Actions**.
3. Settings → Actions → General: allow actions to run.
4. Make `master` your default branch (scheduled builds run from the default
   branch), or change `master` in `.github/workflows/pages.yml`.
5. Change the address in the `og:image` tags of `site/index.html` and
   `site/about.html` to your own Pages address.
6. Run Actions → `pages` → Run workflow. The map is published at
   `https://<your-account>.github.io/<repository>/` and then rebuilds every
   30 minutes. Run `flood-data` and `people-data` once by hand too, so the
   first build has their artifacts.
7. Optional: add the secrets below.

You may delete the agent workflows and `.claude/` if you do not use them.
More on building, publishing and rolling back:
[docs/ops/DEPLOYMENT.md](docs/ops/DEPLOYMENT.md).

## Optional secrets

Add them under Settings → Secrets and variables → Actions. Never put a key in
the code or in `site/`: everything in `site/` and `data/` is public.

| Secret | Used for | Without it |
| --- | --- | --- |
| `HAPI_APP_IDENTIFIER` | HDX HAPI people figures (population, people in need, IPC food security). Free: generated from an app name and an email through the HAPI API. | The `people-data` HAPI step fails and makes no artifact, so the site has no HAPI figures (or keeps the newest artifact it already had). `situation.json` marks HAPI as not available and regions show no figure, never 0. The map and all hazard sources still work. |
| `FIRMS_MAP_KEY` | NASA FIRMS active fire detections (planned fires source). Free map key from NASA FIRMS. | No workflow reads it yet. The fires source stays not available in `situation.json`; nothing else changes. |
| `GOOGLE_FLOOD_API_KEY` | Google Flood Forecasting river forecasts (planned extra flood source). | No workflow reads it yet. Only the Open-Meteo (GloFAS) flood signals are used; nothing else changes. |

## Sources and terms

The About page lists every source with its type, credit line, terms and
update frequency. Full research, licences and decisions:
[docs/research/data-sources.md](docs/research/data-sources.md).

| Source | Type | Credit and terms |
| --- | --- | --- |
| CAP alerting authorities | Official | Each alert keeps its issuing authority and a link to the original message. Feed list: [Alert-Hub.org](https://www.alert-hub.org/) (public domain), from the [WMO Register of Alerting Authorities](https://alertingauthority.wmo.int/). |
| [GDACS](https://www.gdacs.org/About/termofuse.aspx) | Automatic | "GDACS (European Commission JRC, UN OCHA, UNOSAT). Automatic, not reviewed by experts." |
| [USGS Earthquake Hazards Program](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits) | Automatic | Public domain; credit USGS. |
| [NASA EONET](https://eonet.gsfc.nasa.gov/docs/v3) | Automatic, unofficial | "NASA EONET. Unofficial, not an official source of precise spatial or temporal data." No NASA endorsement. |
| [Open-Meteo Flood API](https://open-meteo.com/en/terms) | Model | CC BY 4.0, "Weather data by Open-Meteo.com"; model GloFAS (Copernicus Emergency Management Service). Free for non-commercial use. |
| [HDX HAPI](https://docs.humdata.org/about/hdx-terms-of-service/hapi-terms-of-service) | Automatic | Licence of each dataset, kept with each figure; P-codes OCHA COD-AB via HDX (CC BY-IGO). |
| [IDMC](https://www.internal-displacement.org/terms-of-use/) | Automatic | CC BY 3.0 IGO, preliminary estimate. No IDMC logo or endorsement. |
| [OpenFreeMap](https://openfreemap.org/) | Base map | © OpenMapTiles, data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL). |
| [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/) | Borders | Public domain, in `site/boundaries/` and `cap_alerts/`. |

Software and other credits:

- Code: MIT, see [LICENSE](LICENSE).
- Map library: [MapLibre GL JS](https://maplibre.org/) (BSD-3-Clause, in
  `site/vendor/maplibre`).
- Place search: [Nominatim](https://nominatim.org/) (OpenStreetMap), one
  request per search; only the search words are sent.
- Icons: [Lucide](https://lucide.dev/) (ISC), in `site/assets/icons`.
- CAP parsing: [capparselib](https://pypi.org/project/capparselib/) (MPL 1.1);
  feeds: [feedparser](https://pypi.org/project/feedparser/) (BSD-2-Clause).
- Name and bell logo: Zarzari, in `site/assets/brand` (see
  [docs/design/brand.md](docs/design/brand.md)). If you publish a copy under
  your own name, change them.

If you copy Zarzari, keep these credits and re-read each source's terms:
they can change.

## Limits

- Countries with no CAP feed in the source list are simply empty.
- A feed that is down or unreadable at update time shows no alerts until the
  next successful update; it is listed as failed in `data/status.json`. Each
  feed is tried three times before it counts as failed. A few official feeds
  (India, the Philippines, Viet Nam) cannot be reached from GitHub's machines;
  see `docs/research/cap-landscape.md`.
- Only `Actual`, `Public` alerts are shown. Test messages, cancellations and
  alerts replaced by a later update are left out. When an authority publishes
  the same alert in several languages, the English copy is shown. Zarzari does
  not translate.
- Alerts without an expiry time are shown until 24 hours after they were sent.
- Alerts can arrive up to about 30 minutes late, more when a feed is slow.
- People figures from HDX HAPI can be a year old; IDMC figures are
  preliminary; GDACS, USGS and EONET signals are automatic and not official
  warnings; flood signals are model forecasts and not official warnings.
- Open-Meteo's free API allows non-commercial use only, with daily call
  limits; a commercial copy needs its own plan.
- GitHub Actions schedules can run late or be skipped when GitHub is busy.

## Branches

- `develop` is staging. Every change reaches it through a pull request that
  passes `tests`, `build-site`, review and QA.
- `master` is production: what is on `master` is what GitHub Pages publishes.
  Only the owner merges release pull requests from `develop` into `master`.

This repository started as a fork of
[Significant-Gravitas/AutoGPT](https://github.com/Significant-Gravitas/AutoGPT)
used to build an agent pipeline; the AutoGPT code was removed and remains in
the git history and in tag `archive/upstream-2023-10`.
