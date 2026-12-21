# River flood thresholds (Open-Meteo Flood API, GloFAS v4)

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

`python -m cap_alerts.build_flood_points` (run by hand, never in CI):

1. **Region**: the admin-1 region that holds the point, from our own
   boundaries (no network).
2. **Grid cell**: GloFAS v4 cells are 0.05° (about 5 km). The cell nearest a
   town is often beside the river, and the Open-Meteo docs advise moving the
   point by about 0.1°. The script asks for 14 days of reanalysis for the
   5 × 5 cells around the town (±0.1°) in one request and keeps the cell with
   the highest mean discharge, which is the main stream. `lat` and `lon` are
   that cell. The forecast job asks for exactly that cell
   (`cell_selection=nearest`).
3. **History**: the daily `river_discharge` of that cell from the GloFAS v4
   reanalysis (Open-Meteo model `consolidated_v4`), asked for 1 January 1984
   to 31 December 2024. The reanalysis on Open-Meteo ends in early 2025, so
   2024 is the last full year. Days without a value are left out. **Checked
   21 Dec 2026: Open-Meteo returns no values before 1 January 1997** (models
   `consolidated_v4`, `seamless_v4` and `consolidated_v3`), although its docs
   say 1984. The thresholds computed so far therefore cover 1997-2024 (10,227
   days); `thresholds.years` always records the years actually used. If
   Open-Meteo fills the gap, a `--force` run uses 1984 onwards.
4. **Thresholds**: `p90` and `p99` are the 90th and 99th percentiles of those
   daily values in m³/s, with linear interpolation between ranks (Python
   `statistics.quantiles(..., method="inclusive")`, the same as numpy's
   default). Each point stores them with `thresholds.years`, `first_day`,
   `last_day`, `days`, `method` and `computed` (date of the run).

A forecast peak at or above `p99` is **high**, at or above `p90` is
**elevated**, else none. A point without thresholds always has no level.
Both the thresholds and the forecast come from the same GloFAS v4
hydrological model, so model bias is mostly the same on both sides. These
are still automatic model signals, not official warnings.

## Limits and how to run it

Open-Meteo counts every 14 days of data per location as one API call. One
point's 41-year history therefore costs about 1,070 calls, and all 109 points
about 120,000. The free limits are 5,000 calls an hour and 10,000 a day, so:

- one run stops before it spends more than `--budget` calls (default 4,500,
  about 4 points) and paces its requests under 600 calls a minute;
- the file is saved after each point, and the next run goes on with the
  points that have no thresholds yet (`--force` recomputes all of them);
- run it at most twice a day. All points take about two weeks of runs.

The forecast job needs only 1 call per point and build (7 days of data), so
the pages build stays far under the limits.

## Status

The first run (21 Dec 2026, about 4,400 calls) computed 3 points: Nile at
Dongola (p90 23,013, p99 28,037 m³/s), Nile at Shendi (18,879 / 23,495) and
Blue Nile at Wad Madani (11,667 / 13,899). A fourth point at Atbara town
picked the Nile main stream (the town is at the confluence), so it was moved
upstream to the Atbara at Khashm el Girba and waits for the next run. The
others have `p90` and `p99` set to `null` and get no level until the script
has been run for them. `status.json` → `open_meteo_flood` →
`points_without_thresholds` shows how many are left.
