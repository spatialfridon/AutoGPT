"""Google Flood Forecasting gauges and their latest flood status, joined to regions.

Parked until the owner has an approved API key (waitlist). The key is read only
from the environment variable GOOGLE_FLOOD_API_KEY (GitHub secret of the same
name). Without it nothing is requested, no file is written and the status block
says "not configured".

With a key, one run per build, batched by country: for every country that has
people data (people/summary.json of this build), the REST v1 endpoints
``gauges:searchGaugesByArea`` and ``floodStatus:searchLatestFloodStatusByArea``
are called with the country's ISO 3166-1 alpha-2 ``regionCode``, following
``nextPageToken``. The total number of requests per run is capped at
MAX_REQUESTS. The key travels in the ``X-Goog-Api-Key`` header, never in a URL,
so it cannot end up in logs, errors or data files.

Data licence CC BY 4.0: shown with the attribution "Google Flood Hub". Each
record is one gauge (subhybas_ id) with its flood status (severity, trend,
issued time), source "Google Flood Forecasting", signal_type "automatic", data
date (the status issued time), a Flood Hub link and region_id / country_code /
pcode from the gauge point.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import requests

from . import USER_AGENT
from .eonet import place
from .gdacs import RegionLocator, default_locator
from .idmc import iso2_by_iso3

ENV_KEY = "GOOGLE_FLOOD_API_KEY"
API_ROOT = "https://floodforecasting.googleapis.com/v1"
GAUGES_URL = f"{API_ROOT}/gauges:searchGaugesByArea"
STATUS_URL = f"{API_ROOT}/floodStatus:searchLatestFloodStatusByArea"
SOURCE = "Google Flood Forecasting"
ATTRIBUTION = "Google Flood Hub"
LICENCE = "CC BY 4.0"
SIGNAL_TYPE = "automatic"
OUT_FILE = "google_flood.json"
HUB_LINK = "https://sites.research.google/floods/l/{lat}/{lon}/10/g/{gauge}"
PAGE_SIZE = 1000
MAX_REQUESTS = 400
NOT_CONFIGURED = "not configured"
SEVERITIES = ("EXTREME", "SEVERE", "ABOVE_NORMAL", "NO_FLOODING", "UNKNOWN")

# post(url, body, key) -> parsed JSON response
Post = Callable[[str, dict, str], dict]


def http_post() -> Post:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    def post(url: str, body: dict, key: str) -> dict:
        resp = session.post(url, json=body, headers={"X-Goog-Api-Key": key}, timeout=60)
        resp.raise_for_status()
        return resp.json()

    return post


def people_countries(people_dir: Path) -> list[str]:
    """ISO3 codes of the countries with people data in this build."""
    try:
        summary = json.loads((people_dir / "summary.json").read_text("utf-8"))
        return sorted(c for c, v in summary["by_country"].items() if v.get("regions"))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


class _Budget:
    def __init__(self, post: Post, key: str, limit: int):
        self.post, self.key, self.limit, self.used = post, key, limit, 0

    def pages(self, url: str, region_code: str, field: str) -> list[dict]:
        items: list[dict] = []
        token = ""
        while True:
            if self.used >= self.limit:
                raise RuntimeError(f"request cap of {self.limit} reached")
            body = {"regionCode": region_code, "pageSize": PAGE_SIZE}
            if token:
                body["pageToken"] = token
            self.used += 1
            doc = self.post(url, body, self.key)
            if not isinstance(doc, dict):
                raise ValueError("response is not a JSON object")
            items.extend(i for i in doc.get(field) or [] if isinstance(i, dict))
            token = doc.get("nextPageToken") or ""
            if not token:
                return items


def _latlon(loc) -> tuple[float, float] | None:
    try:
        return float(loc["latitude"]), float(loc["longitude"])
    except (KeyError, TypeError, ValueError):
        return None


def merge(gauges: list[dict], statuses: list[dict]) -> list[dict]:
    """One record per gauge id, with its latest flood status when there is one."""
    status_of = {s["gaugeId"]: s for s in statuses if s.get("gaugeId")}
    records, seen = [], set()
    for g in gauges:
        gid = g.get("gaugeId") or ""
        point = _latlon(g.get("location"))
        if not gid or gid in seen or point is None:
            continue
        seen.add(gid)
        s = status_of.get(gid) or {}
        severity = s.get("severity") if s.get("severity") in SEVERITIES else "UNKNOWN"
        rng = s.get("forecastTimeRange") or {}
        lat, lon = point
        records.append(
            {
                "id": gid,
                "site_name": g.get("siteName") or "",
                "river": g.get("river") or "",
                "lat": lat,
                "lon": lon,
                "quality_verified": bool(g.get("qualityVerified")),
                "has_model": bool(g.get("hasModel")),
                "gauge_source": g.get("source") or "",
                "flood_status": {
                    "severity": severity,
                    "forecast_trend": s.get("forecastTrend") or "",
                    "issued_time": s.get("issuedTime") or "",
                    "forecast_start": rng.get("start") or "",
                    "forecast_end": rng.get("end") or "",
                },
                "link": HUB_LINK.format(lat=lat, lon=lon, gauge=gid),
                "source": SOURCE,
                "signal_type": SIGNAL_TYPE,
                "data_date": s.get("issuedTime") or "",
            }
        )
    return records


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def build(
    out_dir: Path,
    now: datetime,
    key: str | None = None,
    post: Post | None = None,
    locator: RegionLocator | None = None,
    pcodes: dict | None = None,
    max_requests: int = MAX_REQUESTS,
) -> dict:
    """Write google_flood.json and return the status entry. Never raises."""
    key = os.environ.get(ENV_KEY, "") if key is None else key
    status = {
        "source": SOURCE,
        "attribution": ATTRIBUTION,
        "licence": LICENCE,
        "status": NOT_CONFIGURED,
        "requests": 0,
        "countries_requested": 0,
        "records": 0,
        "joined": 0,
        "data_date": "",
        "ok": False,
        "error": None,
        "failed_countries": [],
        "skipped_countries": [],
        "unmapped_countries": [],
        "truncated": False,
    }
    if not key:
        return status
    status["status"] = "configured"
    pcodes = pcodes or {}
    iso2_of = iso2_by_iso3(pcodes)
    iso3_codes = people_countries(out_dir / "people")
    countries = [iso2_of[c] for c in iso3_codes if c in iso2_of]
    # People-data countries with no ISO2 code cannot be requested: list them.
    status["unmapped_countries"] = [c for c in iso3_codes if c not in iso2_of]
    if not countries:
        status["error"] = "no countries with people data in this build"
        return status
    budget = _Budget(post or http_post(), key, max_requests)
    records: list[dict] = []
    for i, cc in enumerate(countries):
        if budget.used >= budget.limit:
            # The request cap stopped the run: list what was never requested.
            status["skipped_countries"] = countries[i:]
            break
        # Intended: if the status pages fail after the gauge pages succeeded, the
        # whole country is dropped and listed in failed_countries. Its gauges
        # would otherwise all show UNKNOWN and look like real "no status" data.
        try:
            gauges = budget.pages(GAUGES_URL, cc, "gauges")
            statuses = budget.pages(STATUS_URL, cc, "floodStatuses")
            records.extend(merge(gauges, statuses))
        except Exception as exc:  # noqa: BLE001 - a failed country is data
            msg = f"{type(exc).__name__}: {exc}".replace(key, "***")[:300]
            status["failed_countries"].append({"country_code": cc, "error": msg})
    # The same gauge may come back for two neighbouring countries.
    unique = {r["id"]: r for r in records}
    records = list(unique.values())
    try:
        place(records, locator or default_locator(), pcodes)
    except Exception as exc:  # noqa: BLE001
        status["error"] = f"{type(exc).__name__}: {exc}"[:300]
        return status
    joined = sum(1 for r in records if r["region_id"])
    data_date = max((r["data_date"] for r in records), default="")
    requested = len(countries) - len(status["skipped_countries"])
    ok_countries = requested - len(status["failed_countries"])
    status.update(
        requests=budget.used,
        countries_requested=requested,
        truncated=bool(status["skipped_countries"]),
        records=len(records),
        joined=joined,
        data_date=data_date,
        ok=ok_countries > 0,
        error=None if ok_countries > 0 else "every country request failed",
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / OUT_FILE).write_text(
        json.dumps(
            {
                "generated": _iso(now),
                "source": SOURCE,
                "attribution": ATTRIBUTION,
                "licence": LICENCE,
                "signal_type": SIGNAL_TYPE,
                "data_date": data_date,
                "records": records,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    return status
