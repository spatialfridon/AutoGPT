# Data sources, licences and terms

Research for Jira epic AGPT-43 "Coverage, layers and people" (story AGPT-50),
first draft 20 December 2026. Every dataset capF shows is listed here before it
is used. A source whose terms do not allow public display or reuse is skipped.

Rules that apply to every row:

- Every layer and every figure names its source and its date or period.
- Keys and app identifiers live only in GitHub secrets or repository variables,
  never in code, commits, tickets or published site files.
- Contact details sent to a service (User-Agent, app identifier) are the
  owner's, kept in repository configuration, and never written into `site/` or
  `data/`.
- Requests are made by scheduled GitHub Actions jobs, cached, and kept well
  under each service's limits. Visitors' browsers never call these APIs.

## Summary

| Source | Used for | Licence / terms | Account | Decision |
| --- | --- | --- | --- | --- |
| [Alert-Hub.org source list](https://alert-hub-sources.s3.amazonaws.com/json) and official CAP feeds | Official alerts (Phase 1) | Public domain list; feeds published by national authorities for public warning. See [cap-landscape.md](cap-landscape.md). | None | **Use** (already live) |
| [Natural Earth](https://www.naturalearthdata.com/about/terms-of-use/) admin-0 and admin-1 | Fallback region outlines (Phase 1) | Public domain. Credit appreciated. | None | **Use** where no COD-AB exists |
| [HDX Global P-Codes](https://data.humdata.org/dataset/global-pcodes), built from [HDX COD-AB](https://data.humdata.org/dataset/cod-ab-global) | P-codes on our admin-1 regions, so people data can be joined by place code (Sprint 3, AGPT-45) | [CC BY-IGO 3.0](https://docs.humdata.org/about/data-licenses) for the global P-code list (read 20 Dec 2026): share and adapt, including commercially, with attribution to OCHA/HDX. Dataset date 18 Dec 2026. Map shapes stay Natural Earth; only the codes are taken. | None (download) | **Use**. `python -m cap_alerts.build_pcodes global_pcodes_adm_1_2.csv 2026-12-18` writes `cap_alerts/admin1_pcodes.json`. Name match, admin-1 then admin-2; a name shared by two places is skipped, and a name shared at admin-1 is not tried at admin-2. Result: 3,606 of 4,329 regions. |
| [HDX HAPI](https://docs.humdata.org/about/hdx-terms-of-service/hapi-terms-of-service) | Population, people in need, IPC food security, displaced people, operational presence, rainfall (Phases 3, 5) | API terms: app identifier on every request, about 1 request per second, max 10,000 rows per call, no disruption. Data licence is the licence of each underlying HDX dataset (`resource_hdx_id`); IPC country data is CC0, CODs are CC BY-IGO. The job stores the licence per dataset and skips any that is not open. Terms re-read 20 Dec 2026: unchanged. | App identifier generated through the API from an app name ("capF") and an email. No password. Kept only in the repository secret `HAPI_APP_IDENTIFIER`. | **Use**. Weekly job `people-data` (admin-1, newest period of each figure). First run 20 Dec 2026: 81 countries, 1,150 areas joined to our regions by P-code, 438 not joined (72% joined); population 1,055 areas, people in need 106, IPC phases 445. Population for Côte d'Ivoire, Indonesia, Pakistan and Somalia skipped: HDX licence "humanitarian use only". |
| [MET Norway Locationforecast](https://docs.api.met.no/doc/TermsOfService) | Unofficial forecast signals (Phase 2) | Data CC BY 4.0 (credit "MET Norway", link to licence, say if changed). Identifying User-Agent with app name and contact email required; under 20 requests/s; honour `Expires` and `If-Modified-Since`; at most 4 decimals in coordinates; spread scheduled requests. | None | **Use** |
| [GDACS](https://www.gdacs.org/About/termofuse.aspx) | Automatic alerts (Phase 2) | Disclaimer only: provided "as is", automatic notifications not reviewed by experts, not a substitute for official alerts, no liability. No restriction on reuse is stated; GDACS is run by the European Commission JRC with UN OCHA and UNOSAT. We show it as "Automatic, not reviewed by experts", credit GDACS and link each event to its GDACS page. Terms re-read 20 Dec 2026: unchanged (also: "should not be used for any decision making without alternate sources of information"). | None | **Use**, with GDACS disclaimer wording. Read from the GDACS RSS feed (`www.gdacs.org/xml/rss.xml`, machine-readable `gdacs:` fields): one request per build, because the JSON event list returns at most 100 events per call. Test run 20 Dec 2026: 267 current or last-24-hour events (247 wildfires, 10 floods, 9 earthquakes, 1 drought), 97% placed on a region by point location. |
| [USGS Earthquake Hazards Program](https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits) | Earthquakes M4.5+ of the last 7 days (Sprint 4, AGPT-90) | US Government public domain: USGS-authored data may be reused without permission. USGS asks to be credited ("U.S. Geological Survey") and its data comes with no warranty. We credit "USGS Earthquake Hazards Program" and link each event to its USGS event page. Read 21 Dec 2026. | None | **Use**. Main build (`cap_alerts.fetch`) makes one request per build to the GeoJSON summary feed `earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson` and writes `data/earthquakes.json` (`cap_alerts/usgs.py`). Each record carries signal_type "automatic" and the feed's generated time as data date. It is placed on a region by its point; offshore events have no region. A GDACS earthquake within 30 minutes and 100 km gets `same_event` ids pointing both ways; the records are not merged and each source counts only its own. GDACS covers 24 hours and USGS 7 days, so most USGS events have no GDACS match. |
| [NASA EONET](https://eonet.gsfc.nasa.gov/docs/v3) | Open severe storms and volcanoes (Sprint 4, AGPT-91) | Open API, no key. NASA content is generally not copyrighted and may be reused; NASA asks to be credited and that its name or logo not imply endorsement. EONET notes that it is not an official source for precise spatial or temporal data: it collects events from upstream sources (for example JTWC, NHC, Smithsonian GVP) and links back to them. We show it as unofficial (signal_type "unofficial"), credit "NASA EONET" and keep the upstream source links of every event. Recorded 21 Dec 2026 from the ticket; the EONET docs page could not be opened from the build environment, so the wording should be re-read there. | None | **Use**, as unofficial. Main build (`cap_alerts.fetch`) makes one request per build to `eonet.gsfc.nasa.gov/api/v3/events/geojson?status=open&category=severeStorms,volcanoes` and writes `data/eonet.json` (`cap_alerts/eonet.py`). Wildfires are skipped on purpose. One record per event at its latest geometry (date and point); the data date is that geometry date. Placed on a region by point; storms over sea have no region. A GDACS tropical cyclone or volcano with the same name, or within 300 km and 2 days, gets `same_event` ids pointing both ways; the records are not merged. |
| [Open-Meteo Flood API](https://open-meteo.com/en/docs/flood-api) (GloFAS v4) | River flood signals (Sprint 4, AGPT-89) | Terms read 21 Dec 2026: free API for non-commercial use (a public non-profit site with no ads is allowed); data CC BY 4.0, credit "Open-Meteo, GloFAS (Copernicus Emergency Management Service)". Free limits 600 calls a minute, 5,000 an hour, 10,000 a day; Open-Meteo counts every 14 days of data per location as one call. Signal type: **automatic** (a forecast model, not an official warning). | None | **Use**. Workflow `flood-data`, twice a day (not every pages build, to stay well under the daily limit): one request for the model run date and the daily `river_discharge` forecast (7 days) for the river points in `cap_alerts/flood_points.json`, at most 50 points per request (3 requests for 109 points), and the thresholds still missing within 4,000 calls a run. The pages build copies the artifact into `data/flood_signals.json`; `status.json` → `open_meteo_flood`. Thresholds p90 "elevated" and p99 "high" from each river's own GloFAS reanalysis history, 10 years 2015-2024 (owner's decision, 21 Dec 2026): see [flood-thresholds.md](flood-thresholds.md). |
| [Copernicus GFM](https://stac.eodc.eu/api/v1/collections/GFM) (CEMS Global Flood Monitoring) | Observed flood extent from Sentinel-1, as flooded km² per region (Sprint 4, AGPT-94, feasibility only) | CEMS terms of use: free access for reproduction, distribution, public communication and adaptation; notice required: "Contains modified Copernicus Emergency Management Service information [year]". Information only, not an official early warning, no warranty. Read 21 Dec 2026; see [GFM feasibility](#copernicus-gfm-feasibility-agpt-94). | None for the public EODC STAC catalogue. The GFM portal and REST API (`portal.gfm.eodc.eu`) need an account with a password and are **not used**. | **Feasible on access and data volume** (measured 21 Dec 2026); runtime to be confirmed by the first run of the follow-up build, see below |
| [FEWS NET Data Warehouse](https://help.fews.net/fdp/data-and-information-use-and-attribution-policy) | Food security outlook CS / ML1 / ML2 (Phase 5) | Use requires attribution as given in each dataset's metadata and a link to FEWS NET; no implied endorsement; some series carry third-party restrictions. Each series' usage policy must be read before use (story AGPT-66). | Public data needs none | **Use**, per-series check in Phase 5 |
| [IDMC](https://www.internal-displacement.org/terms-of-use/) | Displacement (Phase 5) | Content may be reproduced, adapted and publicly shown with attribution to IDMC and a note of changes, in line with CC BY 3.0 IGO. No IDMC logo, no implied endorsement. Terms re-read 20 Dec 2026: unchanged. [HDX Signals](https://docs.humdata.org/about/hdx-signals/datasets/internal-displacements) was checked first: it publishes per-country alerts (30-day sums) built from IDMC data, not events with a location, so it can't place displacement on regions. We use IDMC's own per-country "Internal Displacements Updates (IDU)" datasets on HDX instead (CC BY-IGO, no key). | None | **Use**. Weekly job (`people-data`): one HDX search, then one CSV per country (119), 5 s apart, because HDX answers 429 to faster downloads. Only IDMC's recommended figure per displacement, last 180 days; label "preliminary estimate". |
| [ReliefWeb API](https://apidoc.reliefweb.int/) | Ongoing disasters, epidemics, GLIDE numbers (Phase 5) | API needs a pre-approved `appname`. The [ReliefWeb Terms & Conditions](https://reliefweb.int/terms-conditions) grant only personal, non-commercial use, with no right to redistribute or create derivative works. | Appname request form, reviewed by email | **Not used** (owner's decision, 20 Dec 2026). No ReliefWeb data is fetched; GLIDE records only link out to the ReliefWeb disaster page by GLIDE number. |
| [GLIDE](https://www.glidenumber.net/glide/public/about.jsp) (ADRC) | Disaster identifiers: GLIDE number, hazard, country, date (Phase 5) | No licence is stated. The site discourages using its data for secondary analysis, and the API page asks users to confirm their use to ADRC in writing. The owner chose to build anyway (20 Dec 2026); the written confirmation was sent to ADRC on 20 Dec 2026, no reply yet. Casualty, damage and affected-people fields and free-text comments are never copied or published. | None (written confirmation by email) | **Use, but switched off until ADRC replies** (owner's decision, 21 Dec 2026): the code stays, the weekly step is skipped and no GLIDE data is published. When on, the weekly job (`people-data`) makes one API request for the last 90 days. Each record keeps the GLIDE number, the source "GLIDE", the data date, a link to its GLIDE page and a link to ReliefWeb by GLIDE number. Remove at once if ADRC objects. |
| HDX HAPI rainfall (WFP, CHIRPS) | Rainfall anomaly (Phase 5) | Licence of the HDX "Rainfall Indicators at Subnational Level" datasets, read per country by the job. WFP boundaries do not exactly match COD boundaries; join by P-code and report mismatches. | HAPI app identifier | **Use**, per-dataset check |
| [OpenAQ](https://docs.openaq.org/about/terms) | Air quality (Phase 5, only if capacity) | Free API key (name and email, one per person); attribution to OpenAQ and to each original provider; follow provider terms; no product that duplicates OpenAQ; higher limits are paid. | Free account and API key | **Optional**; only if capacity allows, free tier only |
| [OpenFreeMap](https://openfreemap.org/) | Basemap (already live) | Free, no key; OpenStreetMap data under ODbL with "© OpenStreetMap contributors". | None | **Use** (already live) |

## Derived file: data/situation.json (Sprint 5, AGPT-98)

Not a new source. Every pages build joins hazards and people per admin-1 region
from files already in the build (`cap_alerts/situation.py`, run last by
`cap_alerts.fetch`; no network call). `status.json` → `situation` (regions,
regions with people, regions with an active severe hazard).

- Inputs: `alerts.geojson` + `areas.geojson` (CAP), `gdacs.geojson`,
  `earthquakes.json` (USGS), `eonet.json`, `flood_signals.json`,
  `people/<ISO3>.json` (HDX HAPI) and `people/idmc.json`. A missing or
  unreadable file sets that source `available: false`; the build goes on.
- `sources`: hazards in the fixed order cap, gdacs, usgs, eonet, flood, fires,
  forecast (fires and forecast are not built yet), then the people sources hapi
  and idmc. Type: CAP "official"; GDACS, USGS, EONET (note "unofficial"), HAPI
  and IDMC "automatic"; flood and forecast "model".
- `regions`: by region id, with `people` (`in_need`, `ipc3` = IPC phases 3+4+5,
  `displaced` = IDMC figures of the last 180 days; each `{value, period,
  source, data_date}`, absent when there is no figure) and `hazards` (`source`,
  `type`, `severe`, `active`, `ref`).
- Active: CAP not expired; GDACS, USGS, EONET event in the last 48 hours (or
  GDACS current); flood peak date in the next 72 hours. Severe: CAP Severe or
  Extreme; GDACS Orange or Red; magnitude 6.0 or more; flood level "high";
  EONET never. Lower levels stay in the file with `severe: false` and are
  never counted.
- Hazard type: flood, storm, fire, earthquake, heat, cold or other. CAP types
  come from keywords in the event text and category, checked in that order
  (so "freezing rain" is flood).
- Counting (`situation.count()`, the reference the page must match): a region
  counts once in a total, with its whole figure, and once in each of its
  hazard types; a region without a figure for the group is listed as no data,
  never as 0.

## Not used

- **WHO Disease Outbreak News**: the API returns report text that would need
  parsing. Out of scope for this epic.
- **WMO Severe Weather Information Centre site data**: WMO copyright does not
  allow redistribution (see [cap-landscape.md](cap-landscape.md)). The WMO
  Register of Alerting Authorities is used only to look for missing official
  feeds (story AGPT-49).

## Copernicus GFM feasibility (AGPT-94)

Question: can a scheduled GitHub job, with no server and no account, turn one
day of GFM observed flood extent into a small flooded-km²-per-region summary in
about 20 minutes?

### Access and terms

Checked 21 Dec 2026 from a browser (the build environment cannot reach
`stac.eodc.eu`).

- **Catalogue**: public EODC STAC API `https://stac.eodc.eu/api/v1`, collection
  `GFM` ([tutorial](https://docs.eodc.eu/tutorials/download_gfm_python.html)),
  providers "JRC CEMS" and "EODC". Search needs no login.
- **Assets**: downloaded without a login from `data.eodc.eu` (HTTP 200 on
  `HEAD`, 206 on a `Range` request). The asset used is `ensemble_flood_extent`,
  a 20 m Cloud-Optimised GeoTIFF (ZSTD, 512 px blocks, 15,000 × 15,000 px per
  300 km Equi7Grid tile) with overviews at 40, 80, 160, 320 and 640 m.
- **Per-tile figures in the catalogue**: every item carries `flooded_pixels`,
  `floodable_pixels` and `anomaly_detected` in its properties, so a tile-level
  summary needs no raster at all. A per-region figure needs one overview read.
- **Not used**: the GFM portal and REST API (`portal.gfm.eodc.eu`). They need a
  registered account with a password, which the sprint rule does not allow.
- **Licence**: the collection's `license_link` is the GloFAS/GFM terms of
  service (global-flood.emergency.copernicus.eu/terms-of-service/). The
  [CEMS terms of use](https://ewds.climate.copernicus.eu/licences/terms-of-use-cems),
  where the rights and the notice below were read, give free access for reproduction, distribution, public communication,
  adaptation and combination with other data. Required notice for adapted
  data: "Contains modified Copernicus Emergency Management Service information
  [year]". The data is for information only, is not an official early warning,
  and comes with no warranty.
- **Rate limits**: none documented. The measurement made about 40 requests in
  a few seconds without any `Retry-After` or rate-limit header.

### Measurement

Measured 21 Dec 2026 for the UTC day 19 December 2026, from a browser session
(search through the STAC API, `HEAD` and `Range` requests on the assets). The
raw figures are saved in
[`evidence/gfm-2026-12-19.json`](evidence/gfm-2026-12-19.json). The
script [`scripts/gfm-measure.py`](../../scripts/gfm-measure.py) does the same
on a GitHub runner and adds the per-region pixel counts. It has not been run
there yet, because it needs a `workflow_dispatch` workflow on the default
branch (follow-up build ticket).

| Figure | Value |
| --- | --- |
| Day measured | 2026-12-19 (UTC) |
| Items found that day | 2,302 tiles worldwide (5 search pages of 500, about 1 s with `fields` limited to the properties) |
| Items with `anomaly_detected` | 540; every item reports some `flooded_pixels`, so the flag (or a pixel threshold) is needed to skip noise |
| Overview levels in the GeoTIFFs | 6 (15,000, 7,500, 3,750, 1,875, 937, 468 px; 20 m to 640 m) |
| Whole-tile size of `ensemble_flood_extent` | 0.12 to 2.5 MB, mean 0.43 MB (sample of 20); a whole day about 1 GB |
| Bytes for one tile at 160 m (overview 1,875 px, 16 blocks) | 4.6 to 8.7 KB of block data plus the GeoTIFF header (sample of 8 anomaly tiles) |
| Estimated bytes for one day | about 40 MB for the 540 anomaly tiles at 160 m, about 160 MB for all 2,302 |
| HTTP requests for one day | about 5 searches plus 2 to 3 range requests per tile read |
| Runtime on a GitHub runner | not run; estimated a few minutes (I/O bound, about 1,600 small range requests) |
| Summary JSON size | not run; at most one record per region with flooding, a few tens of KB |

### Decision

**Feasible on access and data volume, measured; runtime not yet measured.**

- **Account (measured)**: none. Search and asset download both work without a
  login.
- **Data volume (measured)**: the GeoTIFFs are Cloud-Optimised with overviews
  and the server answers `Range` with 206. The block data of one tile at 160 m
  is 5 to 9 KB, so a day is tens of MB, not GB.
- **Runtime (estimated, not measured)**: about 1,600 small range reads for
  the 540 anomaly tiles, expected to take a few minutes. It is confirmed only
  when `scripts/gfm-measure.py` or the follow-up build first runs on a GitHub
  runner. **Stop rule:** if that first run takes more than 20 minutes for one
  day, the follow-up build stops and this section is changed to not feasible.

Limits to state with the data: 160 m pixels make the km² approximate, Sentinel-1
sees a place only every few days, and the flood mask has false positives (the
reason for the `anomaly_detected` filter). Signal type: automatic.

Follow-up build (new ticket, not this one; its first step is the runtime measurement above):

- A scheduled GitHub Actions job (daily, like `people-data`) runs a module in
  `cap_alerts/` for the previous UTC day. It keeps only items with
  `anomaly_detected`, the newest item per tile, reads the 160 m overview of
  `ensemble_flood_extent` over regions with people data, and writes one small
  JSON, `gfm.json`: for each region with flooding, the flooded km², the
  observed km², the scene date, and the item ids with links to their STAC
  items.
- The page build copies the newest `gfm.json` into the site, the same way
  `get-people-data.sh` does, and `status.json` gets a `gfm` block: ok or error,
  data date, items read, regions with flooding.
- Every record has signal_type "automatic" (satellite-derived, not reviewed),
  carries the CEMS notice and gives the Equi7Grid area as approximate.

## Attribution lines shown on the site

| Layer | Line |
| --- | --- |
| Official alerts | Issuing authority name, link to the original CAP message, "Source list: Alert-Hub.org" |
| Region outlines | "Boundaries: Natural Earth" (shapes) and "P-codes: OCHA COD-AB via HDX (CC BY-IGO)" where codes are attached (About page change waits for a sprint that may change screens) |
| Automatic alerts | "GDACS (European Commission JRC, UN OCHA, UNOSAT). Automatic, not reviewed by experts." |
| Earthquakes | "USGS Earthquake Hazards Program", with a link to each event page |
| Storms and volcanoes | "NASA EONET. Unofficial, not an official source of precise spatial or temporal data.", with the upstream source links of each event |
| River flood signals | "Open-Meteo, GloFAS (Copernicus Emergency Management Service), CC BY 4.0. Automatic model forecast, not an official warning." |
| Forecast signals | "Forecast data: MET Norway (CC BY 4.0). Unofficial forecast signal, computed by capF." |
| People layers | Dataset name and provider from HDX, licence, reference period, "via HDX HAPI" |
| Food security outlook | "FEWS NET" with the series attribution from its metadata and a link to fews.net |
| Displacement | "IDMC (CC BY 3.0 IGO), preliminary estimate" |
| Air quality | Original provider and "OpenAQ" |

## Accounts

Accounts and identifiers created for capF are listed in each phase report and
in [docs/ops/DEPLOYMENT.md](../ops/DEPLOYMENT.md) (where they are stored, never
their values).

| Service | Phase | Status |
| --- | --- | --- |
| HDX HAPI app identifier | 3 | Generated for "capF" (no password, no account page); stored as repository secret `HAPI_APP_IDENTIFIER` |
| MET Norway (User-Agent contact only) | 2 | No account needed |
| Open-Meteo Flood API | 4 | No account or key (free non-commercial use) |
| ReliefWeb appname | 5 | Not requested: ReliefWeb not used (owner's decision, 20 Dec 2026) |
| GLIDE (ADRC) | 5 | No account. Written confirmation of use sent to ADRC by the owner, 20 Dec 2026; no reply yet |
| FEWS NET Data Warehouse | 5 | No account; deferred because the public API refuses paging past 1,000 rows |
| OpenAQ API key | 5 | Only if capacity allows |
