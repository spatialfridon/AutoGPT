"""IDMC internal displacement events of the last 180 days, joined to regions.

Source: IDMC's Internal Displacement Updates (IDU), published per country on
HDX as "<Country> - Internal Displacements Updates (IDU)" (CC BY-IGO). One HDX
search finds the country datasets; then one CSV download per country. No key.

HDX Signals was checked first: it publishes per-country alerts built from the
same IDU data (30-day sums), not events with a location, so it cannot place
displacement on regions.

Kept: IDMC's recommended figure of each displacement whose date is in the last
180 days. Each record keeps location, figure, cause (disaster,
conflict_violence, development or other), dates, the IDMC event name, source
"IDMC", the label "preliminary estimate" and the data date (when IDMC added
the record). Each record is placed on our admin-1 regions by its point.

Usage: python -m cap_alerts.idmc --out people/idmc.json
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import logging
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import requests

from .gdacs import RegionLocator, default_locator
from .regions import default_pcodes

log = logging.getLogger(__name__)

SEARCH = "https://data.humdata.org/api/action/package_search"
SEARCH_QUERY = {
    "fq": "organization:international-displacement-monitoring-centre-idmc"
    " AND name:*-idmc-idu-events",
    "rows": 500,
}
SOURCE = "IDMC"
CREDIT = "IDMC (CC BY 3.0 IGO), via HDX"
LABEL = "preliminary estimate"
DAYS = 180
PAUSE = 5.0  # seconds between downloads: HDX answers 429 to faster clients
RETRY_WAITS = (60, 180)  # seconds before each new try after a 429, 202 or 5xx
TIMEOUT = 90
# Total time for the country downloads. The weekly job has 50 minutes for the
# people step and this one; one more download can still take up to about 9
# minutes (3 tries of TIMEOUT plus RETRY_WAITS), so 25 minutes leaves room.
BUDGET = 25 * 60
MAX_FAILS_IN_ROW = 5  # a blocked IP should not spend the whole budget
OPEN_LICENCES = {"cc-by", "cc-by-igo", "cc-by-sa", "cc0", "odc-by", "other-pd-nr"}
CAUSES = {
    "disaster": "disaster",
    "conflict": "conflict_violence",
    "conflict and violence": "conflict_violence",
    "development": "development",
}

GetText = Callable[[str, dict], str]


class SourceError(RuntimeError):
    """A failed call to HDX."""


def http_text(sleep=time.sleep) -> GetText:
    # HDX file downloads answer 202 (a bot check with no body) to custom
    # User-Agent strings such as USER_AGENT, so this session keeps the requests
    # library's own User-Agent. The HDX API calls in people.py are not affected.
    session = requests.Session()

    def get(url: str, params: dict) -> str:
        for wait in (*RETRY_WAITS, None):
            try:
                resp = session.get(url, params=params, timeout=TIMEOUT)
            except requests.RequestException as exc:
                raise SourceError(f"{type(exc).__name__} calling {url}") from None
            if resp.status_code == 200:
                resp.encoding = resp.encoding or "utf-8"
                return resp.text
            if wait is None or not (
                resp.status_code in (202, 429) or resp.status_code >= 500
            ):
                raise SourceError(f"HTTP {resp.status_code} from {url}")
            sleep(wait)
        raise AssertionError("unreachable")

    return get


def find_datasets(get: GetText) -> list[dict]:
    """One CSV per country dataset: iso3, url, licence, dataset link."""
    result = json.loads(get(SEARCH, SEARCH_QUERY)).get("result", {})
    out = []
    for pkg in result.get("results", []):
        csvs = [
            r
            for r in pkg.get("resources", [])
            if (r.get("format") or "").lower() == "csv"
            or (r.get("url") or "").endswith(".csv")
        ]
        if not csvs:
            continue
        out.append(
            {
                "dataset": pkg.get("title", ""),
                "dataset_url": f"https://data.humdata.org/dataset/{pkg.get('name', '')}",
                "licence_id": pkg.get("license_id", ""),
                "licence": pkg.get("license_title", "") or pkg.get("license_id", ""),
                "url": csvs[0]["url"],
            }
        )
    return out


def cause(value: str) -> str:
    return CAUSES.get((value or "").strip().lower(), "other")


def _date(value: str) -> date | None:
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


def parse_csv(text: str, today: date, dataset: dict) -> list[dict]:
    """GeoJSON features for recommended figures of the last DAYS days."""
    since = today - timedelta(days=DAYS)
    features = []
    for row in csv.DictReader(io.StringIO(text)):
        if (row.get("role") or "").strip().lower() != "recommended figure":
            continue
        when = _date(row.get("displacement_date") or row.get("displacement_end_date"))
        if when is None or when < since or when > today:
            continue
        try:
            lat = float(row["latitude"])
            lon = float(row["longitude"])
            figure = int(float(row["figure"]))
        except (KeyError, TypeError, ValueError):
            continue
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {
                    "id": row.get("id", ""),
                    "iso3": row.get("iso3", ""),
                    "country": row.get("country", ""),
                    "figure": figure,
                    "qualifier": row.get("qualifier", ""),
                    "cause": cause(row.get("displacement_type", "")),
                    "displacement_date": when.isoformat(),
                    "start_date": (row.get("displacement_start_date") or "")[:10],
                    "end_date": (row.get("displacement_end_date") or "")[:10],
                    "event_name": row.get("event_name", ""),
                    "locations": row.get("locations_name", ""),
                    "source": SOURCE,
                    "credit": CREDIT,
                    "label": LABEL,
                    "data_date": (row.get("created_at") or "")[:10],
                    "dataset": dataset["dataset"],
                    "dataset_url": dataset["dataset_url"],
                    "licence": dataset["licence"],
                },
            }
        )
    return features


def place(
    features: list[dict],
    locator: RegionLocator,
    pcodes: dict,
    iso2_of: dict[str, str] | None = None,
) -> None:
    """Add region_id, country_code and pcode. With iso2_of, only the event's own
    country is searched (faster, and a border point stays in its country)."""
    pcode_of = pcodes.get("regions", {})
    for f in features:
        lon, lat = f["geometry"]["coordinates"]
        props = f["properties"]
        cc = iso2_of.get(props["iso3"]) if iso2_of else None
        if iso2_of and cc is None:
            log.warning(
                "IDMC: no ISO2 code for %r (record %s), searching every country",
                props["iso3"],
                props["id"],
            )
        region = locator.locate(lon, lat, cc)
        props["region_id"] = region["id"] if region else None
        props["country_code"] = region["cc"] if region else None
        props["pcode"] = pcode_of.get(region["id"], {}).get("pcode") if region else None


def iso2_by_iso3(pcodes: dict) -> dict[str, str]:
    """ISO3 -> ISO2 for the countries on our map, from the P-code file."""
    out = {}
    for region_id, row in pcodes.get("regions", {}).items():
        code = row.get("pcode_v2") or ""
        if "." in code:
            out.setdefault(code.split(".")[0], region_id.split("-")[0])
    return out


def build_idmc(
    out_file: Path,
    get: GetText | None = None,
    now: datetime | None = None,
    locator: RegionLocator | None = None,
    pcodes: dict | None = None,
    sleep=time.sleep,
    clock=time.monotonic,
    budget: float = BUDGET,
) -> dict:
    """Fetch, join and write the IDMC events file. Returns its summary.

    Downloads stop when the time budget is spent or after MAX_FAILS_IN_ROW
    failures in a row; the file is then written with what was fetched."""
    get = get or http_text()
    now = now or datetime.now(timezone.utc)
    deadline = clock() + budget
    datasets = find_datasets(get)
    sleep(PAUSE)
    features: list[dict] = []
    failed: list[str] = []
    skipped: list[str] = []
    not_fetched: list[str] = []
    stopped = ""
    fails_in_row = 0
    seen: set[str] = set()
    requests_made = 1
    for ds in datasets:
        if ds["licence_id"] not in OPEN_LICENCES:
            skipped.append(ds["dataset"])
            continue
        if not stopped and clock() >= deadline:
            stopped = f"time budget of {budget / 60:g} minutes spent"
        elif not stopped and fails_in_row >= MAX_FAILS_IN_ROW:
            stopped = f"{fails_in_row} downloads failed in a row"
        if stopped:
            not_fetched.append(ds["dataset"])
            continue
        log.info("IDMC: %s", ds["dataset"])
        requests_made += 1
        try:
            rows = parse_csv(get(ds["url"], {}), now.date(), ds)
            fails_in_row = 0
        except SourceError as exc:
            failed.append(f"{ds['dataset']}: {exc}")
            fails_in_row += 1
            rows = []
        sleep(PAUSE)
        for f in rows:
            key = f["properties"]["id"]
            if key and key in seen:
                continue
            seen.add(key)
            features.append(f)
    pcodes = pcodes or default_pcodes()
    place(features, locator or default_locator(), pcodes, iso2_by_iso3(pcodes))
    joined = sum(1 for f in features if f["properties"]["region_id"])
    summary = {
        "source": SOURCE,
        "label": LABEL,
        "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "days": DAYS,
        "requests": requests_made,
        "datasets": len(datasets),
        "datasets_failed": failed,
        "datasets_skipped_for_licence": skipped,
        "datasets_not_fetched": not_fetched,
        "stopped_early": stopped,
        "records": len(features),
        "countries": len({f["properties"]["iso3"] for f in features}),
        "joined": joined,
        "share_joined": round(joined / len(features), 3) if features else 0.0,
        "by_cause": {
            c: sum(f["properties"]["cause"] == c for f in features)
            for c in ("disaster", "conflict_violence", "development", "other")
        },
        "data_date": max((f["properties"]["data_date"] for f in features), default=""),
    }
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "generated": summary["generated"],
                "source": SOURCE,
                "credit": CREDIT,
                "label": LABEL,
                "summary": summary,
                "features": features,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    if stopped:
        log.warning(
            "IDMC: stopped early (%s); %d not fetched", stopped, len(not_fetched)
        )
    return summary


def status_block(path: Path) -> dict:
    """The idmc entry for status.json: the weekly summary, or why it is missing."""
    try:
        summary = json.loads(path.read_text(encoding="utf-8"))["summary"]
    except FileNotFoundError:
        return {"source": SOURCE, "ok": False, "error": "no IDMC data in this build"}
    except (OSError, ValueError, KeyError, TypeError):
        return {"source": SOURCE, "ok": False, "error": "IDMC file is unreadable"}
    if not isinstance(summary, dict):
        return {"source": SOURCE, "ok": False, "error": "IDMC file is unreadable"}
    return dict(summary, ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="people/idmc.json", help="output file")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        s = build_idmc(Path(args.out))
    except (SourceError, ValueError) as exc:
        log.error("IDMC data failed: %s", exc)
        return 1
    log.info(
        "IDMC: %s records from %s countries, %s joined; %s datasets failed",
        s["records"],
        s["countries"],
        s["share_joined"],
        len(s["datasets_failed"]),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
