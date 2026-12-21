"""USGS earthquakes of magnitude 4.5 and above in the last 7 days, joined to regions.

One request per build: the USGS GeoJSON summary feed "M4.5+ past 7 days".
USGS data is US Government public domain; we credit the USGS Earthquake Hazards
Program and link each event to its USGS event page.

Each record keeps id, magnitude, place text, time (UTC), depth, PAGER alert
level (may be empty), tsunami flag and event URL, plus source, signal_type
"automatic" and the data date (when USGS generated the feed). Each event is
placed on our admin-1 regions by its point. Offshore events have no region and
count as not joined.

Same-event links: a GDACS earthquake within SAME_EVENT_MINUTES and SAME_EVENT_KM
of a USGS event is the same earthquake. Both records keep their own data and get
``same_event`` ids pointing at each other; nothing is merged, and each source's
totals count only its own records.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

from .gdacs import RegionLocator, default_locator

FEED_URL = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_week.geojson"
SOURCE = "USGS Earthquake Hazards Program"
SIGNAL_TYPE = "automatic"
LICENCE = "US Government public domain"
OUT_FILE = "earthquakes.json"
SAME_EVENT_MINUTES = 30
SAME_EVENT_KM = 100.0


def _iso_ms(ms) -> str:
    if not isinstance(ms, (int, float)) or isinstance(ms, bool):
        return ""
    t = datetime.fromtimestamp(ms / 1000, tz=timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_iso(value: str) -> datetime | None:
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=timezone.utc
        )
    except (TypeError, ValueError):
        return None


def parse_feed(text: str) -> tuple[list[dict], str]:
    """Records for every event in the feed, and the feed's generated time."""
    doc = json.loads(text)
    if not isinstance(doc, dict) or doc.get("type") != "FeatureCollection":
        raise ValueError("not a GeoJSON FeatureCollection")
    data_date = _iso_ms((doc.get("metadata") or {}).get("generated"))
    records = []
    seen = set()
    for f in doc.get("features") or []:
        props = f.get("properties") or {}
        coords = (f.get("geometry") or {}).get("coordinates") or []
        eid = f.get("id") or ""
        try:
            lon, lat = float(coords[0]), float(coords[1])
        except (IndexError, TypeError, ValueError):
            continue
        if not eid or eid in seen:
            continue
        seen.add(eid)
        depth = coords[2] if len(coords) > 2 else None
        records.append(
            {
                "id": eid,
                "magnitude": props.get("mag"),
                "place": props.get("place") or "",
                "time": _iso_ms(props.get("time")),
                "depth_km": depth if isinstance(depth, (int, float)) else None,
                "alert": props.get("alert") or "",
                "tsunami": bool(props.get("tsunami")),
                "url": props.get("url") or "",
                "lon": lon,
                "lat": lat,
                "source": SOURCE,
                "signal_type": SIGNAL_TYPE,
                "data_date": data_date,
                "same_event": [],
            }
        )
    return records, data_date


def place(records: list[dict], locator: RegionLocator, pcodes: dict) -> None:
    """Add region_id, country_code and pcode (None for offshore events)."""
    pcode_of = pcodes.get("regions", {})
    for r in records:
        region = locator.locate(r["lon"], r["lat"])
        r["region_id"] = region["id"] if region else None
        r["country_code"] = region["cc"] if region else None
        r["pcode"] = pcode_of.get(region["id"], {}).get("pcode") if region else None


def distance_km(lon1: float, lat1: float, lon2: float, lat2: float) -> float:
    """Great-circle distance (haversine, mean Earth radius 6371 km)."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 6371.0 * math.asin(min(1.0, math.sqrt(a)))


def usgs_ref(record: dict) -> str:
    return f"usgs:{record['id']}"


def gdacs_ref(props: dict) -> str:
    return f"gdacs:{props['eventtype']}:{props['eventid']}"


def link_same_events(records: list[dict], gdacs_features: list[dict]) -> int:
    """Point matching USGS and GDACS earthquakes at each other. Returns pairs."""
    pairs = 0
    quakes = [
        f
        for f in gdacs_features
        if (f.get("properties") or {}).get("eventtype") == "EQ"
    ]
    for f in quakes:
        f["properties"].setdefault("same_event", [])
    for r in records:
        t = _parse_iso(r["time"])
        if t is None:
            continue
        for f in quakes:
            props = f["properties"]
            gt = _parse_iso(props.get("fromdate", ""))
            if gt is None or abs((gt - t).total_seconds()) > SAME_EVENT_MINUTES * 60:
                continue
            glon, glat = f["geometry"]["coordinates"][:2]
            if distance_km(r["lon"], r["lat"], glon, glat) > SAME_EVENT_KM:
                continue
            if gdacs_ref(props) not in r["same_event"]:
                r["same_event"].append(gdacs_ref(props))
            if usgs_ref(r) not in props["same_event"]:
                props["same_event"].append(usgs_ref(r))
            pairs += 1
    return pairs


def _link_gdacs_file(out_dir: Path, records: list[dict]) -> int:
    """Link to the GDACS records of this build and rewrite gdacs.geojson.

    An unreadable gdacs.geojson raises, so build() records it in
    same_event_error instead of hiding it."""
    path = out_dir / "gdacs.geojson"
    doc = json.loads(path.read_text(encoding="utf-8"))
    features = doc["features"]
    pairs = link_same_events(records, features)
    path.write_text(
        json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    return pairs


def build(
    out_dir: Path,
    get,
    now: datetime,
    locator: RegionLocator | None = None,
    pcodes: dict | None = None,
) -> dict:
    """Write earthquakes.json and return the status entry. Never raises.

    Run after gdacs.build so the GDACS earthquakes of the same build can be
    linked."""
    status = {
        "source": SOURCE,
        "url": FEED_URL,
        "licence": LICENCE,
        "requests": 0,
        "records": 0,
        "countries": 0,
        "joined": 0,
        "share_joined": 0.0,
        "same_event_pairs": 0,
        "data_date": "",
        "ok": False,
        "error": None,
    }
    records: list[dict] = []
    data_date = ""
    try:
        status["requests"] = 1
        text = get(FEED_URL, "application/geo+json, application/json", 60)
        records, data_date = parse_feed(text)
        place(records, locator or default_locator(), pcodes or {})
        status["ok"] = True
    except Exception as exc:  # noqa: BLE001 - a failed source is data, not a crash
        status["error"] = f"{type(exc).__name__}: {exc}"[:300]
        records, data_date = [], ""
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        status["same_event_pairs"] = _link_gdacs_file(out_dir, records)
    except Exception as exc:  # noqa: BLE001 - linking is optional
        status["same_event_error"] = f"{type(exc).__name__}: {exc}"[:300]
    joined = sum(1 for r in records if r["region_id"])
    status.update(
        records=len(records),
        countries=len({r["country_code"] for r in records if r["country_code"]}),
        joined=joined,
        share_joined=round(joined / len(records), 3) if records else 0.0,
        data_date=data_date,
    )
    (out_dir / OUT_FILE).write_text(
        json.dumps(
            {
                "generated": now.astimezone(timezone.utc).strftime(
                    "%Y-%m-%dT%H:%M:%SZ"
                ),
                "source": SOURCE,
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
