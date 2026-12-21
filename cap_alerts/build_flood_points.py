"""Recompute the river thresholds in cap_alerts/flood_points.json (run by hand).

For each river point without thresholds (all points with --force):

1. Region: the admin-1 region holding the point (our boundaries, no network).
2. Grid cell: GloFAS v4 cells are 0.05 degrees, and the cell nearest a town
   is often beside the river. The 5 x 5 cells around the point (+-0.1 degree,
   as the Open-Meteo docs advise) are asked for 14 days of reanalysis in one
   call; the cell with the highest mean discharge (the main stream) is kept.
3. Thresholds: the daily river_discharge of that cell from the GloFAS v4
   reanalysis (Open-Meteo model consolidated_v4), START to END, one call.
   p90 and p99 are the 90th and 99th percentiles of all days with a value,
   linear interpolation between ranks (Python statistics.quantiles,
   method "inclusive", the same as numpy's default).

History: 10 years, 2015-2024 (owner's decision, 21 Dec 2026: the full
1997-2024 history would take about two weeks of runs under the free limits).
Open-Meteo counts every 14 days of data per location as one API call, so one
point's 10-year history plus the grid snap costs about 290 calls. A run stops
before it would spend more than --budget calls (default 4,000, under the free
5,000 an hour) and paces its requests under 600 calls a minute. The file is
saved after each point, so the next run goes on where the last one stopped.
The flood-data workflow runs it twice a day (free limit 10,000 calls a day)
and keeps the file in its artifact; --previous takes the thresholds already
computed from the last artifact.

Usage: python -m cap_alerts.build_flood_points [--points FILE] [--previous FILE]
       [--budget 4000] [--force]
"""

from __future__ import annotations

import argparse
import json
import logging
import statistics
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable

import requests

from . import USER_AGENT
from .flood import API_URL, POINTS
from .gdacs import RegionLocator, default_locator

log = logging.getLogger(__name__)

MODEL = "consolidated_v4"
START = date(2015, 1, 1)  # 10 years (owner's decision, 21 Dec 2026)
END = date(2024, 12, 31)  # last full year of the reanalysis on Open-Meteo
SNAP_DAYS = 14
SNAP_END = date(2024, 9, 14)
STEP = 0.05  # GloFAS v4 grid
REACH = 2  # cells on each side: +-0.1 degree
CELLS = (2 * REACH + 1) ** 2
BUDGET = 4000
PER_MINUTE = 600
TIMEOUT = 180
METHOD = (
    "p90 and p99 of the daily river_discharge of the GloFAS v4 reanalysis"
    " (Open-Meteo consolidated_v4) at the grid cell, all days with a value;"
    " linear interpolation between ranks"
)

GetJson = Callable[[dict], object]


def http_json() -> GetJson:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    def get(params: dict) -> object:
        resp = session.get(API_URL, params=params, timeout=TIMEOUT)
        resp.raise_for_status()
        return resp.json()

    return get


def cost(locations: int, start: date, end: date) -> float:
    """API calls Open-Meteo counts: 14 days per location is one call."""
    return locations * max(1.0, ((end - start).days + 1) / 14)


def cells_around(lat: float, lon: float) -> list[tuple[float, float]]:
    """Centres of the grid cells within REACH cells of the point."""

    def centre(v: float) -> float:
        return round((round((v - STEP / 2) / STEP) + 0.5) * STEP, 3)

    clat, clon = centre(lat), centre(lon)
    return [
        (round(clat + i * STEP, 3), round(clon + j * STEP, 3))
        for i in range(-REACH, REACH + 1)
        for j in range(-REACH, REACH + 1)
    ]


def _query(cells: list[tuple[float, float]], start: date, end: date) -> dict:
    return {
        "latitude": ",".join(f"{c[0]:g}" for c in cells),
        "longitude": ",".join(f"{c[1]:g}" for c in cells),
        "daily": "river_discharge",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "models": MODEL,
        "cell_selection": "nearest",
    }


def _answers(data) -> list[dict]:
    return data if isinstance(data, list) else [data]


def _values(answer: dict) -> list[float]:
    return [
        float(v)
        for v in (answer.get("daily") or {}).get("river_discharge") or []
        if v is not None
    ]


def snap(get: GetJson, lat: float, lon: float) -> tuple[float, float]:
    """The cell near the point with the highest mean discharge."""
    cells = cells_around(lat, lon)
    start = date.fromordinal(SNAP_END.toordinal() - SNAP_DAYS + 1)
    answers = _answers(get(_query(cells, start, SNAP_END)))
    best, best_mean = cells[len(cells) // 2], -1.0
    for cell, answer in zip(cells, answers):
        values = _values(answer)
        mean = sum(values) / len(values) if values else -1.0
        if mean > best_mean:
            best, best_mean = cell, mean
    return best


def thresholds(values: list[float]) -> tuple[float, float]:
    cuts = statistics.quantiles(values, n=100, method="inclusive")
    return round(cuts[89], 2), round(cuts[98], 2)


def history(get: GetJson, lat: float, lon: float, start: date, end: date):
    answer = _answers(get(_query([(lat, lon)], start, end)))[0]
    daily = answer.get("daily") or {}
    return [
        (d, float(v))
        for d, v in zip(daily.get("time") or [], daily.get("river_discharge") or [])
        if v is not None
    ]


def locate(point: dict, locator: RegionLocator) -> str | None:
    cc = point.get("country_code")
    for lon, lat in ((point["lon"], point["lat"]), point.get("site", [None, None])):
        if lon is None:
            continue
        region = locator.locate(lon, lat, cc)
        if region:
            return region["id"]
    return None


KEEP = ("lat", "lon", "site", "p90", "p99", "thresholds")


def take_previous(doc: dict, previous: dict, start: date = START) -> int:
    """Copy thresholds computed in an earlier run (same point id and site, same
    first year) into doc. Returns how many points were taken."""
    old = {p["id"]: p for p in previous.get("points", []) if p.get("p99") is not None}
    taken = 0
    for p in doc["points"]:
        q = old.get(p["id"])
        if p.get("p99") is not None or q is None:
            continue
        site = p.get("site", [p["lon"], p["lat"]])
        if q.get("site", [q["lon"], q["lat"]]) != site:
            continue
        if not str((q.get("thresholds") or {}).get("years", "")).startswith(
            str(start.year)
        ):
            continue
        p.update({k: q[k] for k in KEEP if k in q})
        taken += 1
    return taken


def update(
    path: Path = POINTS,
    get: GetJson | None = None,
    budget: float = BUDGET,
    force: bool = False,
    start: date = START,
    end: date = END,
    locator: RegionLocator | None = None,
    sleep=time.sleep,
    today: date | None = None,
    previous: dict | None = None,
) -> dict:
    """Fill region ids and thresholds in the points file. Returns a summary."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    taken = take_previous(doc, previous, start) if previous else 0
    locator = locator or default_locator()
    for p in doc["points"]:
        if force or not p.get("region_id"):
            p["region_id"] = locate(p, locator)
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", "utf-8")
    get = get or http_json()
    today = today or datetime.now(timezone.utc).date()
    spent, done, failed = 0.0, 0, []
    todo = [p for p in doc["points"] if force or p.get("p99") is None]
    for p in todo:
        snap_cost = cost(CELLS, date(2000, 1, 1), date(2000, 1, SNAP_DAYS))
        if spent + snap_cost + cost(1, start, end) > budget:
            break
        try:
            site = p.setdefault("site", [p["lon"], p["lat"]])
            lat, lon = snap(get, site[1], site[0])
            spent += snap_cost
            sleep(60 * snap_cost / PER_MINUTE * 1.1)
            pairs = history(get, lat, lon, start, end)
            spent += cost(1, start, end)
            sleep(60 * cost(1, start, end) / PER_MINUTE * 1.1)
            if len(pairs) < 365 * 9:
                raise ValueError(f"only {len(pairs)} days with a value")
        except Exception as exc:  # noqa: BLE001 - go on with the next point
            failed.append(f"{p['id']}: {type(exc).__name__}: {exc}"[:200])
            log.warning("flood points: %s", failed[-1])
            continue
        p90, p99 = thresholds([v for _, v in pairs])
        p.update(
            lat=lat,
            lon=lon,
            p90=p90,
            p99=p99,
            thresholds={
                "years": f"{pairs[0][0][:4]}-{pairs[-1][0][:4]}",
                "first_day": pairs[0][0],
                "last_day": pairs[-1][0],
                "days": len(pairs),
                "method": METHOD,
                "computed": today.isoformat(),
            },
        )
        p["region_id"] = locate(p, locator) or p.get("region_id")
        done += 1
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", "utf-8")
        log.info("flood points: %s p90 %s p99 %s", p["id"], p90, p99)
    left = sum(1 for p in doc["points"] if p.get("p99") is None)
    return {
        "computed": done,
        "taken": taken,
        "failed": failed,
        "left": left,
        "calls": round(spent),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--points", default=str(POINTS), help="points file")
    parser.add_argument("--budget", type=float, default=BUDGET, help="API calls")
    parser.add_argument("--force", action="store_true", help="recompute all points")
    parser.add_argument(
        "--previous", help="points file of an earlier run (thresholds to keep)"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    previous = None
    if args.previous and Path(args.previous).is_file():
        previous = json.loads(Path(args.previous).read_text(encoding="utf-8"))
    s = update(
        Path(args.points), budget=args.budget, force=args.force, previous=previous
    )
    log.info(
        "flood points: %s taken from the last run, %s computed, %s failed, "
        "%s left; about %s API calls",
        s["taken"],
        s["computed"],
        len(s["failed"]),
        s["left"],
        s["calls"],
    )
    return 1 if s["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
