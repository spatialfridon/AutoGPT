"""River flood signals from the Open-Meteo Flood API (GloFAS v4) as
data/flood_signals.json.

Twice a day, in the flood-data workflow (python -m cap_alerts.flood), not in
every pages build: GloFAS runs once a day, and about 110 points cost about 110
API calls per run, so per-build requests would use half the free daily limit.
The river points in flood_points.json (main rivers of the countries with HDX
HAPI people data) are sent in batches of at most BATCH points (comma-separated
coordinates) for the daily river_discharge forecast of the next 7 days, plus
one request for the model run date (meta.json of the GloFAS forecast). The
workflow keeps flood_signals.json and flood_status.json as its artifact; the
pages build copies them into data/ (scripts/get-flood-data.sh) and
status_block() puts the status into status.json.

For each point the record keeps the forecast peak discharge, its date and the
threshold it passes: p99 of the river's own daily history -> "high", p90 ->
"elevated", else none. Thresholds come from the GloFAS reanalysis and are
computed with python -m cap_alerts.build_flood_points (10 years, 2015-2024).

These are automatic model signals, not official warnings. Terms: free API for
non-commercial use, data CC BY 4.0, credit CREDIT.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

API_URL = "https://flood-api.open-meteo.com/v1/flood"
META_URL = "https://flood-api.open-meteo.com/data/glofas_forecast_v4/static/meta.json"
POINTS = Path(__file__).with_name("flood_points.json")
SOURCE = "Open-Meteo Flood API (GloFAS)"
CREDIT = "Open-Meteo, GloFAS (Copernicus Emergency Management Service)"
LICENCE = "CC BY 4.0"
SIGNAL_TYPE = "automatic"
NOTE = "Automatic river discharge forecast from a model. Not an official warning."
MODEL = "forecast_v4"
FORECAST_DAYS = 7
BATCH = 50  # points per request
TIMEOUT = 60
LEVELS = (("p99", "high"), ("p90", "elevated"))  # highest first


def load_points(path: Path = POINTS) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["points"]


def forecast_url(points: list[dict]) -> str:
    query = {
        "latitude": ",".join(f"{p['lat']:g}" for p in points),
        "longitude": ",".join(f"{p['lon']:g}" for p in points),
        "daily": "river_discharge",
        "forecast_days": FORECAST_DAYS,
        "models": MODEL,
        "cell_selection": "nearest",
    }
    return API_URL + "?" + urlencode(query, safe=",")


def run_date(meta_text: str) -> str:
    """The model run date (YYYY-MM-DD) from the GloFAS forecast meta.json."""
    seconds = json.loads(meta_text)["last_run_initialisation_time"]
    return datetime.fromtimestamp(int(seconds), timezone.utc).strftime("%Y-%m-%d")


def peak(daily: dict) -> tuple[float | None, str | None]:
    """Highest forecast discharge and its date; (None, None) without values."""
    best = (None, None)
    for day, value in zip(daily.get("time") or [], daily.get("river_discharge") or []):
        if value is None:
            continue
        if best[0] is None or value > best[0]:
            best = (float(value), day)
    return best


def level(value: float | None, point: dict) -> tuple[str | None, str | None]:
    """(level, threshold name) passed by the value, or (None, None)."""
    if value is None:
        return None, None
    for name, label in LEVELS:
        limit = point.get(name)
        if limit is not None and value >= limit:
            return label, name
    return None, None


def valid_daily(answer) -> dict | None:
    """The "daily" block of one answer if it has the expected shape, else None:
    "time" and "river_discharge" lists of the same length, numbers or null."""
    daily = answer.get("daily") if isinstance(answer, dict) else None
    if not isinstance(daily, dict):
        return None
    times, values = daily.get("time"), daily.get("river_discharge")
    if not isinstance(times, list) or not isinstance(values, list):
        return None
    if len(times) != len(values):
        return None
    if any(v is not None and not isinstance(v, (int, float)) for v in values):
        return None
    return daily


def signal(point: dict, daily: dict, data_date: str | None, pcode_of: dict) -> dict:
    value, day = peak(daily)
    label, threshold = level(value, point)
    region_id = point.get("region_id")
    return {
        "id": point["id"],
        "point": point["name"],
        "river": point["river"],
        "lat": point["lat"],
        "lon": point["lon"],
        "iso3": point["iso3"],
        "country_code": point["country_code"],
        "region_id": region_id,
        "pcode": pcode_of.get(region_id, {}).get("pcode") if region_id else None,
        "peak_discharge": value,
        "peak_date": day,
        "level": label,
        "threshold": threshold,
        "p90": point.get("p90"),
        "p99": point.get("p99"),
        "unit": "m³/s",
        "source": SOURCE,
        "credit": CREDIT,
        "signal_type": SIGNAL_TYPE,
        "data_date": data_date,
    }


def build(out_dir: Path, get, now: datetime, points=None, pcodes=None) -> dict:
    """Write flood_signals.json and return the status entry. Never raises.

    get(url, accept, timeout) -> text, the same getter as the CAP feeds."""
    status = {
        "source": SOURCE,
        "url": API_URL,
        "signal_type": SIGNAL_TYPE,
        "requests": 0,
        "points": 0,
        "records": 0,
        "signals": {"high": 0, "elevated": 0, "none": 0},
        "points_without_thresholds": 0,
        "joined": 0,
        "share_joined": 0.0,
        "data_date": None,  # null when the model run date could not be read
        "ok": False,
        "error": None,
    }
    records: list[dict] = []
    errors: list[str] = []
    try:
        points = load_points() if points is None else points
        pcode_of = (pcodes or {}).get("regions", {})
        status["points"] = len(points)
        status["points_without_thresholds"] = sum(
            1 for p in points if p.get("p90") is None or p.get("p99") is None
        )
        status["requests"] += 1
        try:
            status["data_date"] = run_date(get(META_URL, "application/json", TIMEOUT))
        except Exception as exc:  # noqa: BLE001 - the forecasts are still useful
            errors.append(f"model run date: {type(exc).__name__}: {exc}")
        for start in range(0, len(points), BATCH):
            batch = points[start : start + BATCH]
            status["requests"] += 1
            try:
                data = json.loads(get(forecast_url(batch), "application/json", TIMEOUT))
                if isinstance(data, dict):
                    data = [data]
                if len(data) != len(batch):
                    raise ValueError(f"{len(data)} answers for {len(batch)} points")
            except Exception as exc:  # noqa: BLE001 - one batch never stops the rest
                errors.append(
                    f"points {start + 1}-{start + len(batch)}: "
                    f"{type(exc).__name__}: {exc}"
                )
                continue
            malformed = []
            for point, answer in zip(batch, data):
                daily = valid_daily(answer)
                if daily is None:
                    # A malformed answer is an error, not a point without a signal.
                    malformed.append(point["id"])
                    continue
                records.append(signal(point, daily, status["data_date"], pcode_of))
            if malformed:
                errors.append(
                    f"points {start + 1}-{start + len(batch)}: {len(malformed)} "
                    f"malformed answers ({', '.join(malformed[:5])})"
                )
    except Exception as exc:  # noqa: BLE001 - a failed source is data, not a crash
        errors.append(f"{type(exc).__name__}: {exc}")
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "flood_signals.json").write_text(
            json.dumps(
                {
                    "generated": now.astimezone(timezone.utc).strftime(
                        "%Y-%m-%dT%H:%M:%SZ"
                    ),
                    "source": SOURCE,
                    "credit": CREDIT,
                    "licence": LICENCE,
                    "signal_type": SIGNAL_TYPE,
                    "note": NOTE,
                    "data_date": status["data_date"],
                    "forecast_days": FORECAST_DAYS,
                    "signals": records,
                },
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
    except Exception as exc:  # noqa: BLE001 - a write error never stops the build
        errors.append(f"writing flood_signals.json: {type(exc).__name__}: {exc}")
    joined = sum(1 for r in records if r["pcode"])
    status.update(
        records=len(records),
        signals={
            "high": sum(r["level"] == "high" for r in records),
            "elevated": sum(r["level"] == "elevated" for r in records),
            "none": sum(r["level"] is None for r in records),
        },
        joined=joined,
        share_joined=round(joined / len(records), 3) if records else 0.0,
        ok=not errors,
        error="; ".join(errors)[:300] or None,
    )
    return status


STATUS_FILE = "flood_status.json"


def status_block(data_dir: Path) -> dict:
    """The status of the newest flood-data run, as copied into the site."""
    try:
        status = json.loads((data_dir / STATUS_FILE).read_text(encoding="utf-8"))
        if isinstance(status, dict):
            return status
        raise ValueError("not an object")
    except FileNotFoundError:
        pass
    except Exception as exc:  # noqa: BLE001 - a bad file is data, not a crash
        return {
            "source": SOURCE,
            "signal_type": SIGNAL_TYPE,
            "ok": False,
            "error": f"{STATUS_FILE}: {type(exc).__name__}: {exc}"[:300],
        }
    return {
        "source": SOURCE,
        "signal_type": SIGNAL_TYPE,
        "ok": False,
        "error": "no flood data in this build",
    }


def http_get():
    import requests

    from . import USER_AGENT

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    def get(url: str, accept: str, timeout: float) -> str:
        resp = session.get(url, headers={"Accept": accept}, timeout=timeout)
        resp.raise_for_status()
        return resp.text

    return get


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="River flood signals (Open-Meteo)")
    parser.add_argument("--points", default=str(POINTS), help="points file")
    parser.add_argument("--out", required=True, help="output folder")
    args = parser.parse_args(argv)
    from .regions import default_pcodes

    out = Path(args.out)
    status = build(
        out,
        http_get(),
        datetime.now(timezone.utc),
        points=load_points(Path(args.points)),
        pcodes=default_pcodes(),
    )
    status["generated"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    (out / STATUS_FILE).write_text(
        json.dumps(status, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    print(json.dumps(status, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
