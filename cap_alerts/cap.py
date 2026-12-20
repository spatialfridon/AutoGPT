"""Turn one CAP message into a GeoJSON feature.

Parsing is done by capparselib; this module only picks the fields the map needs
and converts CAP polygons and circles to GeoJSON.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone

from capparselib.parsers import CAPParser
from dateutil import parser as dateparser
from lxml import objectify

from .regions import RegionIndex, default_index
from .sources import Source

SEVERITIES = ("Extreme", "Severe", "Moderate", "Minor", "Unknown")
CIRCLE_POINTS = 32


class CAPError(ValueError):
    """The document is not a CAP message we can use."""


def _text(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def parse_time(value) -> datetime | None:
    text = _text(value)
    if not text:
        return None
    try:
        parsed = dateparser.isoparse(text)
    except (ValueError, OverflowError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def polygon_to_ring(text: str) -> list[list[float]] | None:
    """CAP polygon 'lat,lon lat,lon ...' -> closed GeoJSON ring [[lon, lat], ...]."""
    ring = []
    for pair in _text(text).replace("\n", " ").split():
        try:
            lat, lon = (float(x) for x in pair.split(",")[:2])
        except ValueError:
            return None
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            return None
        ring.append([round(lon, 5), round(lat, 5)])
    if len(ring) < 3:
        return None
    if ring[0] != ring[-1]:
        ring.append(ring[0])
    if len(ring) < 4:
        return None
    return ring


def circle_to_ring(text: str) -> list[list[float]] | None:
    """CAP circle 'lat,lon radius_km' -> polygon ring approximating the circle."""
    try:
        centre, radius = _text(text).split()
        lat, lon = (float(x) for x in centre.split(",")[:2])
        radius_km = float(radius)
    except ValueError:
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180) or radius_km < 0:
        return None
    radius_km = max(radius_km, 1.0)
    ring = []
    dlat = radius_km / 111.32
    dlon = radius_km / (111.32 * max(math.cos(math.radians(lat)), 0.01))
    for i in range(CIRCLE_POINTS):
        a = 2 * math.pi * i / CIRCLE_POINTS
        ring.append(
            [
                round(max(-180.0, min(180.0, lon + dlon * math.cos(a))), 5),
                round(max(-90.0, min(90.0, lat + dlat * math.sin(a))), 5),
            ]
        )
    ring.append(ring[0])
    return ring


def area_geometry(areas) -> dict | None:
    """All polygons and circles of the CAP areas as one MultiPolygon."""
    rings = []
    for area in areas or []:
        for poly in area.get("polygons", []):
            ring = polygon_to_ring(poly)
            if ring:
                rings.append([ring])
        for circle in area.get("circles", []):
            ring = circle_to_ring(circle)
            if ring:
                rings.append([ring])
    if not rings:
        return None
    return {"type": "MultiPolygon", "coordinates": rings}


def single_area_geometry(area: dict) -> dict | None:
    """The polygons and circles of one CAP area, or None."""
    return area_geometry([area])


def cap_areas(info: dict) -> list[dict]:
    """Name, geocodes and shape of every CAP area of an info block."""
    areas = []
    for area in info.get("cap_area") or []:
        geometry = single_area_geometry(area)
        geocodes = [
            {"name": _text(g.get("valueName")), "value": _text(g.get("value"))}
            for g in area.get("geocodes") or []
            if _text(g.get("value"))
        ]
        areas.append(
            {
                "name": _text(area.get("area_description")),
                "geocodes": geocodes,
                "has_shape": geometry is not None,
                "geometry": geometry,
            }
        )
    return areas


def _pick_info(infos: list[dict], preferred: str = "en") -> dict:
    for info in infos:
        if _text(info.get("cap_language")).lower().startswith(preferred):
            return info
    return infos[0]


class LenientCAPParser(CAPParser):
    """capparselib, but alerts that break the strict XSD are still read.

    Many official feeds publish small schema errors (for example a sender with
    a comma in <references>). capparselib validates against the XSD first; when
    that fails we read the same document without the schema and let
    capparselib map the fields as usual. ``schema_valid`` records which path
    was used.
    """

    schema_valid = True

    def get_objectified_xml(self):
        try:
            return super().get_objectified_xml()
        except Exception:
            self.schema_valid = False
            parser = objectify.makeparser(recover=True, remove_blank_text=True)
            return objectify.fromstring(self.xml, parser)


def parse_cap(xml: str) -> list[dict]:
    """Parse a CAP document with capparselib. Raises CAPError if unusable."""
    try:
        parser = LenientCAPParser(xml, recover=True)
        alerts = parser.as_dict()
    except Exception as exc:  # capparselib raises bare Exception
        raise CAPError(str(exc) or exc.__class__.__name__) from exc
    if not alerts or not any(a.get("cap_info") or a.get("cap_id") for a in alerts):
        raise CAPError("no CAP alert in document")
    for alert in alerts:
        alert["_schema_valid"] = parser.schema_valid
    return alerts


def alert_to_feature(
    alert: dict,
    source: Source,
    link: str,
    country_points: dict,
    index: RegionIndex | None = None,
) -> dict | None:
    """One CAP alert -> GeoJSON feature, or None when it must not be shown."""
    if _text(alert.get("cap_status")) != "Actual":
        return None
    if _text(alert.get("cap_scope")) not in ("Public", ""):
        return None
    if _text(alert.get("cap_message_type")) == "Cancel":
        return None
    infos = alert.get("cap_info") or []
    if not infos:
        return None
    info = _pick_info(infos)
    sent = parse_time(alert.get("cap_sent"))
    if sent is None:
        return None
    expires = [parse_time(i.get("cap_expires")) for i in infos]
    expires = [e for e in expires if e is not None]
    severity = _text(info.get("cap_severity")) or "Unknown"
    if severity not in SEVERITIES:
        severity = "Unknown"

    geometry = area_geometry(info.get("cap_area"))
    area_shape = geometry is not None
    if geometry is None:
        point = country_points.get(source.country_code)
        if point is None:
            return None
        geometry = {"type": "Point", "coordinates": [point["lon"], point["lat"]]}

    index = index or default_index()
    areas = []
    for area in cap_areas(info):
        placed = index.place(source.country_code, area)
        areas.append(
            {
                "name": area["name"],
                "geocodes": area["geocodes"],
                "match": placed["match"],
                "region_ids": placed["region_ids"],
                "_geometry": area["geometry"],
            }
        )
    matches = {a["match"] for a in areas}
    if "outline" in matches:
        placement = "outline"
    elif matches & {"code", "name"}:
        placement = "region"
    else:
        placement = "none"

    area_desc = "; ".join(
        _text(a.get("area_description"))
        for a in info.get("cap_area") or []
        if _text(a.get("area_description"))
    )
    country = source.country or (country_points.get(source.country_code) or {}).get(
        "name", ""
    )
    properties = {
        "id": _text(alert.get("cap_id")),
        "headline": _text(info.get("cap_headline")) or _text(info.get("cap_event")),
        "event": _text(info.get("cap_event")),
        "category": _text(info.get("cap_category")),
        "severity": severity,
        "urgency": _text(info.get("cap_urgency")) or "Unknown",
        "certainty": _text(info.get("cap_certainty")) or "Unknown",
        "sent": iso(sent),
        "onset": iso(parse_time(info.get("cap_onset"))),
        "expires": iso(max(expires)) if expires else None,
        "area": area_desc,
        "area_shape": area_shape,
        "areas": areas,
        "placement": placement,
        "description": _text(info.get("cap_description"))[:2000],
        "instruction": _text(info.get("cap_instruction"))[:1000],
        "language": _text(info.get("cap_language")),
        "msg_type": _text(alert.get("cap_message_type")),
        "schema_valid": bool(alert.get("_schema_valid", True)),
        "references": _text(alert.get("cap_references")),
        "authority": source.authority,
        "source_id": source.source_id,
        "register_url": source.register_url,
        "country": country,
        "country_code": source.country_code,
        "link": link,
        "web": _text(info.get("cap_link")),
    }
    return {"type": "Feature", "geometry": geometry, "properties": properties}
