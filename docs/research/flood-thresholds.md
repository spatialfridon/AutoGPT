# River flood thresholds (Open-Meteo Flood API, GloFAS v4)

**Owner's decision, 21 Dec 2026 06:50 UTC (decision card, Fridon): "10-year history, merge now".** Thresholds use 2015-2024 instead of the ticket's 1984 onwards, and the points fill over the first days of scheduled runs.

Story AGPT-89. Terms and attribution: see the Open-Meteo row in
[data-sources.md](data-sources.md).

## River points

`cap_alerts/flood_points.json` lists 109 points (at most 150 allowed) on the
main rivers of countries with HDX HAPI people data: Sudan, South Sudan,
Ethiopia, Somalia, Kenya, DR Congo, Central African Republic, Cameroon, Chad,
Niger, Mali, Burkina Faso, Nigeria, Mozambique, Malawi, Madagascar,
Afghanistan, Pakistan, Bangladesh, Myanmar, Nepal, Syria, Iraq, Ukraine, Haiti,
Colombia, Venezuela, Honduras, Guatemala, Senegal, Mauritania, Guinea and the
Philippines. Each point is a town on the river (`site`, [lon, lat]) with its
name, river, ISO3 and ISO2 codes and our admin-1 `region_id`. The flood job
adds the P-code of that region to every record, so the signal joins to the
people data.

## How the thresholds are computed

`python -m cap_alerts.build_flood_points`, run twice a day by the
`flood-data` workflow until every point has thresholds:

1. **Region**: the admin-1 region that holds the point, from our own
   boundaries (no network).
2. **Grid cell**: GloFAS v4 cells are 0.05° (about 5 km). The cell nearest a
   town is often beside the river, and the Open-Meteo docs advise moving the
   point by about 0.1°. The script asks for 14 days of reanalysis for the
   5 × 5 cells around the town (±0.1°) in one request and keeps the cell with
   the highest mean discharge, which is the main stream. `lat` and `lon` are
   that cell. The forecast asks for exactly that cell (`cell_selection=nearest`).
3. **History: 10 years, 1 January 2015 to 31 December 2024** (owner's
   decision, 21 Dec 2026). The daily `river_discharge` of that cell from the
   GloFAS v4 reanalysis (Open-Meteo model `consolidated_v4`); 2024 is the last
   full year on Open-Meteo. Days without a value are left out; a point needs
   at least 9 years of values. The longer history was dropped because it
   would take about two weeks of runs under the free limits (Open-Meteo has
   no reanalysis values before 1997, although its docs say 1984). Ten years
   of daily values (about 3,650 days) are enough for the 90th and 99th
   percentiles, which are passed on about 365 and 37 of those days.
4. **Thresholds**: `p90` and `p99` are the 90th and 99th percentiles of those
   daily values in m³/s, with linear interpolation between ranks (Python
   `statistics.quantiles(..., method="inclusive")`, the same as numpy's
   default). Each point stores them with `thresholds.years`, `first_day`,
   `last_day`, `days`, `method` and `computed` (date of the run).

A forecast peak at or above `p99` is **high**, at or above `p90` is
**elevated**, else none. A point without thresholds has no level yet.
Both the thresholds and the forecast come from the same GloFAS v4
hydrological model, so model bias is mostly the same on both sides. These
are still automatic model signals, not official warnings.

## Limits and how it runs

Open-Meteo counts every 14 days of data per location as one API call. One
point's 10-year history plus the grid snap costs about 290 calls, all 109
points about 31,000. The free limits are 5,000 calls an hour and 10,000 a day.

- The scheduled `flood-data` workflow (separate devops pull request) runs at 05:41 and 17:41 UTC. Each run fills
  thresholds within a budget of 4,000 calls (about 13 points), pacing its
  requests under 600 calls a minute, then asks for the 7-day forecast of all
  points (about 110 calls, batches of at most 50 points). That is at most
  about 8,300 calls a day. All points are filled after about 4 days; after
  that a run costs about 110 calls.
- The thresholds computed so far are kept in the workflow's `flood-data`
  artifact and taken over by the next run (`--previous`), so nothing is
  committed. The file in the repository lists the points; to keep thresholds
  for good, copy the artifact's `flood_points.json` into the repository in a
  pull request.
- The pages build makes no Open-Meteo request: it copies the newest artifact
  (`scripts/get-flood-data.sh`) into `data/` (`flood_signals.json`,
  `flood_status.json`, `flood_points.json`). GloFAS runs once a day, so twice
  a day is fresh enough.

## Status

21 Dec 2026: the switch to 10 years reset the 3 points computed earlier on
1997-2024, so all 109 points start without thresholds and fill in the first
days of `flood-data` runs. `status.json` → `open_meteo_flood` →
`points_without_thresholds` shows how many are left.
