"""GDACS automatic disaster alerts as data/gdacs.geojson, joined to regions.

One request per build: the GDACS RSS feed (www.gdacs.org/xml/rss.xml) lists
every current event with machine-readable gdacs: fields (event type, id, alert
level, dates, country, ISO3, coordinates). The JSON event-list API returns at
most 100 events per call, so the full listing would need several paged calls.

Kept: earthquakes (EQ), tropical cyclones (TC), floods (FL), volcanoes (VO),
droughts (DR) and wildfires (WF) that are still current, or that ended in the
last 24 hours. Each event keeps its GDACS page link, alert level, type, date
range, source "GDACS" and the data date (GDACS's last change to the event).

GDACS alerts are automatic and not reviewed by experts; they are not official
warnings. Every event carries that note.

Each event is placed on our admin-1 regions by its point location (Natural
Earth outlines in site/boundaries/admin1.geojson).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlencode

from lxml import etree

FEED_URL = "https://www.gdacs.org/xml/rss.xml"
SOURCE = "GDACS"
NOTE = "Automatic, not reviewed by experts. Not an official warning."
CREDIT = "GDACS (European Commission JRC, UN OCHA, UNOSAT)"
TYPES = ("EQ", "TC", "FL", "VO", "DR", "WF")
WINDOW = timedelta(hours=24)
NS = {
    "gdacs": "http://www.gdacs.org",
    "geo": "http://www.w3.org/2003/01/geo/wgs84_pos#",
}
BOUNDARIES = (
    Path(__file__).resolve().parents[1] / "site" / "boundaries" / "admin1.geojson"
)


def _text(item, path: str) -> str:
    node = item.find(path, NS)
    return (node.text or "").strip() if node is not None and node.text else ""


def _time(value: str) -> datetime | None:
    if not value:
        return None
    try:
        t = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _iso(t: datetime | None) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if t else ""


def report_url(event_type: str, event_id: str) -> str:
    return "https://www.gdacs.org/report.aspx?" + urlencode(
        {"eventtype": event_type, "eventid": event_id}
    )


def parse_feed(xml: str, now: datetime) -> list[dict]:
    """GeoJSON features for the kept events, without region placement."""
    parser = etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=True)
    root = etree.fromstring(xml.encode("utf-8"), parser)
    features = []
    seen = set()
    for item in root.iter("item"):
        etype = _text(item, "gdacs:eventtype")
        eid = _text(item, "gdacs:eventid")
        if etype not in TYPES or not eid or (etype, eid) in seen:
            continue
        current = _text(item, "gdacs:iscurrent").lower() == "true"
        start = _time(_text(item, "gdacs:fromdate"))
        end = _time(_text(item, "gdacs:todate"))
        if not current and not (end and end >= now - WINDOW):
            continue
        try:
            lat = float(_text(item, "geo:Point/geo:lat"))
            lon = float(_text(item, "geo:Point/geo:long"))
        except ValueError:
            continue
        seen.add((etype, eid))
        severity = item.find("gdacs:severity", NS)
        features.append(
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [lon, lat]},
                "properties": {
                    "eventtype": etype,
                    "eventid": eid,
                    "episodeid": _text(item, "gdacs:episodeid"),
                    "title": _text(item, "title"),
                    "alertlevel": _text(item, "gdacs:alertlevel"),
                    "severity": (
                        (severity.text or "").strip() if severity is not None else ""
                    ),
                    "fromdate": _iso(start),
                    "todate": _iso(end),
                    "current": current,
                    "country": _text(item, "gdacs:country"),
                    "iso3": _text(item, "gdacs:iso3"),
                    "glide": _text(item, "gdacs:glide"),
                    "url": report_url(etype, eid),
                    "source": SOURCE,
                    "credit": CREDIT,
                    "note": NOTE,
                    "data_date": _iso(_time(_text(item, "gdacs:datemodified"))),
                },
            }
        )
    return features


class RegionLocator:
    """Finds the admin-1 region that contains a point (ray casting)."""

    def __init__(self, boundaries: dict):
        self.regions = []
        for f in boundaries["features"]:
            geom = f["geometry"]
            polys = (
                geom["coordinates"]
                if geom["type"] == "MultiPolygon"
                else [geom["coordinates"]]
            )
            for poly in polys:
                # poly[0] is the outer ring; holes (poly[1:]) lie inside it.
                xs = [p[0] for p in poly[0]]
                ys = [p[1] for p in poly[0]]
                bbox = (min(xs), min(ys), max(xs), max(ys))
                self.regions.append((bbox, poly, f["properties"]))

    def locate(self, lon: float, lat: float, cc: str | None = None) -> dict | None:
        """The region holding the point; only that country's regions if cc is given."""
        if cc is not None:
            if not hasattr(self, "_by_cc"):
                self._by_cc: dict[str, list] = {}
                for entry in self.regions:
                    self._by_cc.setdefault(entry[2].get("cc"), []).append(entry)
            candidates = self._by_cc.get(cc, [])
        else:
            candidates = self.regions
        for (x0, y0, x1, y1), poly, props in candidates:
            if x0 <= lon <= x1 and y0 <= lat <= y1 and _in_polygon(lon, lat, poly):
                return props
        return None


def _in_ring(x: float, y: float, ring: list) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _in_polygon(x: float, y: float, poly: list) -> bool:
    return _in_ring(x, y, poly[0]) and not any(_in_ring(x, y, h) for h in poly[1:])


@lru_cache(maxsize=1)
def default_locator() -> RegionLocator:
    return RegionLocator(json.loads(BOUNDARIES.read_text(encoding="utf-8")))


def place(features: list[dict], locator: RegionLocator, pcodes: dict) -> None:
    """Add region_id, country_code and pcode to each event (None if at sea)."""
    pcode_of = pcodes.get("regions", {})
    for f in features:
        lon, lat = f["geometry"]["coordinates"]
        region = locator.locate(lon, lat)
        props = f["properties"]
        props["region_id"] = region["id"] if region else None
        props["country_code"] = region["cc"] if region else None
        props["pcode"] = pcode_of.get(region["id"], {}).get("pcode") if region else None


def build(out_dir: Path, get, now: datetime, locator=None, pcodes=None) -> dict:
    """Write gdacs.geojson and return the status entry. Never raises."""
    status = {
        "source": SOURCE,
        "url": FEED_URL,
        "requests": 0,
        "records": 0,
        "joined": 0,
        "share_joined": 0.0,
        "ok": False,
        "error": None,
        "data_date": "",
    }
    features: list[dict] = []
    try:
        status["requests"] = 1
        xml = get(FEED_URL, "application/rss+xml, application/xml", 60)
        features = parse_feed(xml, now)
        if locator is None:
            locator = default_locator()
        place(features, locator, pcodes or {})
        status["ok"] = True
    except Exception as exc:  # noqa: BLE001 - a failed source is data, not a crash
        status["error"] = f"{type(exc).__name__}: {exc}"[:300]
        features = []
    joined = sum(1 for f in features if f["properties"].get("region_id"))
    status.update(
        records=len(features),
        joined=joined,
        share_joined=round(joined / len(features), 3) if features else 0.0,
        data_date=max((f["properties"]["data_date"] for f in features), default=""),
        by_type={
            t: sum(f["properties"]["eventtype"] == t for f in features) for t in TYPES
        },
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "gdacs.geojson").write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "generated": _iso(now),
                "source": SOURCE,
                "credit": CREDIT,
                "note": NOTE,
                "features": features,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    return status
