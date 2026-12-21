"""NASA EONET open severe storms and volcanoes, joined to regions.

One request per build: the EONET v3 GeoJSON events endpoint, open events of the
categories "severeStorms" and "volcanoes". Wildfires are skipped on purpose.
EONET is not an official source of precise spatial or temporal data, so every
record carries signal_type "unofficial".

The GeoJSON endpoint returns one feature per event geometry (an event that moved
has several). We keep one record per event: id, title, category, the date and
point of its latest geometry, the EONET link and the upstream source links,
plus source, signal_type and data date (the latest geometry date). Each event is
placed on our admin-1 regions by its latest point; storms over sea have no
region and count as not joined.

Same-event links: a GDACS tropical cyclone (for a storm) or volcano (for a
volcano) is the same event when its name matches, or when it lies within
SAME_EVENT_KM and its dates are within SAME_EVENT_DAYS of the EONET date. Both
records keep their own data and get ``same_event`` ids pointing at each other;
nothing is merged.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .gdacs import RegionLocator, default_locator
from .usgs import distance_km

FEED_URL = (
    "https://eonet.gsfc.nasa.gov/api/v3/events/geojson"
    "?status=open&category=severeStorms,volcanoes"
)
SOURCE = "NASA EONET"
SIGNAL_TYPE = "unofficial"
NOTE = "Not an official source of precise spatial or temporal data."
OUT_FILE = "eonet.json"
CATEGORIES = ("severeStorms", "volcanoes")
GDACS_TYPE = {"severeStorms": "TC", "volcanoes": "VO"}
SAME_EVENT_KM = 300.0
SAME_EVENT_DAYS = 2

_STORM_WORDS = re.compile(
    r"\b(super|severe|very|extremely|intense|tropical|subtropical|post|extra"
    r"|cyclonic|cyclone|storm|depression|typhoon|hurricane|invest)\b",
    re.I,
)


def _parse_iso(value) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _iso(t: datetime | None) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t else ""


def _point(geometry) -> tuple[float, float] | None:
    """Lon/lat of a Point, or the mean of a Polygon's outer ring."""
    geometry = geometry or {}
    coords = geometry.get("coordinates")
    try:
        if geometry.get("type") == "Point":
            return float(coords[0]), float(coords[1])
        if geometry.get("type") == "Polygon":
            ring = coords[0]
            if len(ring) > 1 and ring[0] == ring[-1]:
                ring = ring[:-1]
            lons = [float(p[0]) for p in ring]
            lats = [float(p[1]) for p in ring]
            return sum(lons) / len(lons), sum(lats) / len(lats)
    except (IndexError, TypeError, ValueError, ZeroDivisionError):
        return None
    return None


def _category(props: dict) -> str:
    for c in props.get("categories") or []:
        cid = c.get("id") if isinstance(c, dict) else None
        if cid in CATEGORIES:
            return cid
    return ""


def _sources(props: dict) -> list[dict]:
    out = []
    for s in props.get("sources") or []:
        if isinstance(s, dict) and s.get("url"):
            out.append({"id": s.get("id") or "", "url": s["url"]})
    return out


def parse_feed(text: str) -> list[dict]:
    """One record per open storm or volcano, at its latest dated point."""
    doc = json.loads(text)
    if not isinstance(doc, dict) or doc.get("type") != "FeatureCollection":
        raise ValueError("not a GeoJSON FeatureCollection")
    latest: dict[str, tuple[datetime, tuple[float, float], dict]] = {}
    order: list[str] = []
    for f in doc.get("features") or []:
        if not isinstance(f, dict):
            continue
        props = f.get("properties") or {}
        eid = props.get("id") or ""
        point = _point(f.get("geometry"))
        date = _parse_iso(props.get("date"))
        if not eid or point is None or date is None or not _category(props):
            continue
        if eid not in latest:
            order.append(eid)
        elif latest[eid][0] >= date:
            continue
        latest[eid] = (date, point, props)
    records = []
    for eid in order:
        date, (lon, lat), props = latest[eid]
        records.append(
            {
                "id": eid,
                "title": props.get("title") or "",
                "category": _category(props),
                "date": _iso(date),
                "lon": lon,
                "lat": lat,
                "link": props.get("link") or "",
                "sources": _sources(props),
                "source": SOURCE,
                "signal_type": SIGNAL_TYPE,
                "data_date": _iso(date),
                "same_event": [],
            }
        )
    return records


def place(records: list[dict], locator: RegionLocator, pcodes: dict) -> None:
    """Add region_id, country_code and pcode (None for storms over sea)."""
    pcode_of = pcodes.get("regions", {})
    for r in records:
        region = locator.locate(r["lon"], r["lat"])
        r["region_id"] = region["id"] if region else None
        r["country_code"] = region["cc"] if region else None
        r["pcode"] = pcode_of.get(region["id"], {}).get("pcode") if region else None


def _norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def eonet_name(record: dict) -> str:
    """Storm or volcano name from an EONET title ("Typhoon Man-yi" -> "manyi")."""
    title = record.get("title") or ""
    if record.get("category") == "volcanoes":
        m = re.match(r"\s*(.+?)\s+volcano\b", title, re.I)
        return _norm(m.group(1) if m else title.split(",")[0])
    name = _STORM_WORDS.sub(" ", title.split(",")[0])
    name = re.sub(r"\b\d+[A-Z]?\b", " ", name)  # "Tropical Cyclone 03B"
    return _norm(name)


def gdacs_name(props: dict) -> str:
    """Name from a GDACS title ("... tropical cyclone MAN-YI-24 ..." -> "manyi")."""
    title = props.get("title") or ""
    if props.get("eventtype") == "VO":
        m = re.search(r"for\s+(.+?)\s+volcano\b", title, re.I)
    else:
        m = re.search(r"(?:cyclone|storm|depression)\s+([A-Za-z][\w-]*)", title, re.I)
    if not m:
        return ""
    return _norm(re.sub(r"-\d{2}$", "", m.group(1)))


def eonet_ref(record: dict) -> str:
    return f"eonet:{record['id']}"


def gdacs_ref(props: dict) -> str:
    return f"gdacs:{props['eventtype']}:{props['eventid']}"


def _dates_close(t: datetime, props: dict) -> bool:
    start = _parse_iso(props.get("fromdate")) or _parse_iso(props.get("todate"))
    end = _parse_iso(props.get("todate")) or start
    if start is None:
        return False
    slack = timedelta(days=SAME_EVENT_DAYS)
    return start - slack <= t <= end + slack


def is_same_event(record: dict, feature: dict) -> bool:
    props = feature.get("properties") or {}
    if props.get("eventtype") != GDACS_TYPE.get(record["category"]):
        return False
    name = eonet_name(record)
    if name and len(name) >= 3 and name == gdacs_name(props):
        return True
    t = _parse_iso(record["date"])
    try:
        glon, glat = (float(c) for c in feature["geometry"]["coordinates"][:2])
    except (KeyError, TypeError, ValueError):
        return False
    return (
        t is not None
        and _dates_close(t, props)
        and distance_km(record["lon"], record["lat"], glon, glat) <= SAME_EVENT_KM
    )


def link_same_events(records: list[dict], gdacs_features: list[dict]) -> int:
    """Point matching EONET and GDACS events at each other. Returns pairs."""
    pairs = 0
    candidates = [
        f
        for f in gdacs_features
        if (f.get("properties") or {}).get("eventtype") in GDACS_TYPE.values()
    ]
    for f in candidates:
        f["properties"].setdefault("same_event", [])
    for r in records:
        for f in candidates:
            if not is_same_event(r, f):
                continue
            props = f["properties"]
            if gdacs_ref(props) not in r["same_event"]:
                r["same_event"].append(gdacs_ref(props))
            if eonet_ref(r) not in props["same_event"]:
                props["same_event"].append(eonet_ref(r))
            pairs += 1
    return pairs


def _link_gdacs_file(out_dir: Path, records: list[dict]) -> int:
    """Link to the GDACS records of this build and rewrite gdacs.geojson."""
    path = out_dir / "gdacs.geojson"
    doc = json.loads(path.read_text(encoding="utf-8"))
    pairs = link_same_events(records, doc["features"])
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
    """Write eonet.json and return the status entry. Never raises.

    Run after gdacs.build so the GDACS events of the same build can be linked."""
    status = {
        "source": SOURCE,
        "url": FEED_URL,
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
    try:
        status["requests"] = 1
        text = get(FEED_URL, "application/geo+json, application/json", 60)
        records = parse_feed(text)
        place(records, locator or default_locator(), pcodes or {})
        status["ok"] = True
    except Exception as exc:  # noqa: BLE001 - a failed source is data, not a crash
        status["error"] = f"{type(exc).__name__}: {exc}"[:300]
        records = []
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        status["same_event_pairs"] = _link_gdacs_file(out_dir, records)
    except Exception as exc:  # noqa: BLE001 - linking is optional
        status["same_event_error"] = f"{type(exc).__name__}: {exc}"[:300]
    joined = sum(1 for r in records if r["region_id"])
    data_date = max((r["data_date"] for r in records), default="")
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
                "generated": _iso(now),
                "source": SOURCE,
                "signal_type": SIGNAL_TYPE,
                "note": NOTE,
                "data_date": data_date,
                "records": records,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    return status
