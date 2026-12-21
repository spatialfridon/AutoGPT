"""Hazards and people per region as data/situation.json, with the counting rules.

Built at every pages build from files already in the build output folder; no new
source and no network call. Run by cap_alerts.fetch after every other source is
written. A missing or unreadable input file marks that source "available":
false; nothing here raises.

Inputs: alerts.geojson + areas.geojson (CAP), gdacs.geojson, earthquakes.json
(USGS), eonet.json (NASA EONET), flood_signals.json (Open-Meteo),
people/<ISO3>.json (HDX HAPI) and people/idmc.json (IDMC).

Counting rules (owner, AGPT-98):

- Active: CAP alert not expired; GDACS, USGS or EONET event in the last
  ACTIVE_HOURS hours (or GDACS current); flood peak in the next FLOOD_HOURS.
- Severe: CAP Severe or Extreme; GDACS Orange or Red; magnitude 6 or more;
  flood level "high". EONET is never severe. Lower levels stay in the file
  (severe false) but are never counted.
- A region counts once in a total, with the whole region's figure, never a
  share. A region without a figure for the group is "no data", never 0.

count() is the reference implementation; the page computes the same numbers.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

OUT_FILE = "situation.json"
ACTIVE_HOURS = 48
FLOOD_HOURS = 72
DISPLACED_DAYS = 180
MAGNITUDE_SEVERE = 6.0
HAZARD_TYPES = ("flood", "storm", "fire", "earthquake", "heat", "cold", "other")
PEOPLE_GROUPS = ("in_need", "ipc3", "displaced", "population")
IPC3_PHASES = ("3", "4", "5")
PACKAGE = Path(__file__).parent
INDEX = PACKAGE / "admin1_index.json"
COUNTRIES = PACKAGE / "country_points.json"

# Fixed hazard list, in this order.
HAZARD_SOURCES = (
    {"id": "cap", "name": "Official CAP alerts", "type": "official"},
    {"id": "gdacs", "name": "GDACS", "type": "automatic"},
    {"id": "usgs", "name": "USGS Earthquake Hazards Program", "type": "automatic"},
    {
        "id": "eonet",
        "name": "NASA EONET",
        "type": "automatic",
        "note": "unofficial",
    },
    {"id": "flood", "name": "Open-Meteo Flood API (GloFAS)", "type": "model"},
    {"id": "fires", "name": "Fires", "type": "automatic"},
    {"id": "forecast", "name": "Forecast signals", "type": "model"},
)
# Type labels: owner decision of 21 Dec 2026 (docs/design/AGPT-97.md).
PEOPLE_SOURCES = (
    {"id": "hapi", "name": "HDX HAPI", "type": "official"},
    {"id": "idmc", "name": "IDMC", "type": "preliminary"},
)

GDACS_TYPE = {"FL": "flood", "TC": "storm", "WF": "fire", "EQ": "earthquake"}
EONET_TYPE = {"severeStorms": "storm", "volcanoes": "other"}
# CAP event text and category -> hazard type, checked in this order.
CAP_TYPE = (
    ("flood", re.compile(r"flood|\brain|inundation")),
    ("storm", re.compile(r"storm|wind|cyclone|hurricane|typhoon|thunder|tornado")),
    ("fire", re.compile(r"fire")),
    ("earthquake", re.compile(r"earthquake")),
    ("heat", re.compile(r"heat|high temperature")),
    ("cold", re.compile(r"cold|frost|snow|\bice\b|\bicy\b|winter")),
)


def _parse_time(value) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _parse_date(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read(path: Path):
    """Parsed JSON, or None when the file is missing or unreadable."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _recent(t: datetime | None, now: datetime) -> bool:
    return t is not None and t >= now - timedelta(hours=ACTIVE_HOURS)


def cap_type(event: str, category: str = "") -> str:
    text = f"{event} {category}".lower()
    for name, pattern in CAP_TYPE:
        if pattern.search(text):
            return name
    return "other"


def _hazard(source, htype, severe, active, ref) -> dict:
    return {
        "source": source,
        "type": htype,
        "severe": bool(severe),
        "active": bool(active),
        "ref": ref,
    }


# Each reader returns (hazards per region id, data date) or raises.


def cap_hazards(out_dir: Path, now: datetime):
    alerts = json.loads((out_dir / "alerts.geojson").read_text(encoding="utf-8"))
    areas = json.loads((out_dir / "areas.geojson").read_text(encoding="utf-8"))
    by_id = {}
    for f in alerts.get("features") or []:
        p = f.get("properties") or {}
        by_id.setdefault(p.get("id"), p)
    out: dict[str, list] = {}
    seen = set()
    for a in areas.get("features") or []:
        ap = a.get("properties") or {}
        p = by_id.get(ap.get("alert_id"))
        if p is None:
            continue
        expires = _parse_time(p.get("expires"))
        hazard = _hazard(
            "cap",
            cap_type(p.get("event") or "", p.get("category") or ""),
            p.get("severity") in ("Severe", "Extreme"),
            expires is None or expires > now,
            p.get("link") or p.get("id"),
        )
        for rid in ap.get("region_ids") or []:
            if (rid, p.get("id")) not in seen:
                seen.add((rid, p.get("id")))
                out.setdefault(rid, []).append(hazard)
    return out, alerts.get("generated") or ""


def gdacs_hazards(out_dir: Path, now: datetime):
    doc = json.loads((out_dir / "gdacs.geojson").read_text(encoding="utf-8"))
    out: dict[str, list] = {}
    for f in doc.get("features") or []:
        p = f.get("properties") or {}
        if not p.get("region_id"):
            continue
        last = _parse_time(p.get("todate")) or _parse_time(p.get("fromdate"))
        out.setdefault(p["region_id"], []).append(
            _hazard(
                "gdacs",
                GDACS_TYPE.get(p.get("eventtype"), "other"),
                p.get("alertlevel") in ("Orange", "Red"),
                p.get("current") is True or _recent(last, now),
                p.get("url") or f"{p.get('eventtype')}:{p.get('eventid')}",
            )
        )
    dates = [f["properties"].get("data_date") or "" for f in doc.get("features", [])]
    return out, max(dates, default="") or doc.get("generated") or ""


def usgs_hazards(out_dir: Path, now: datetime):
    doc = json.loads((out_dir / "earthquakes.json").read_text(encoding="utf-8"))
    out: dict[str, list] = {}
    for r in doc.get("records") or []:
        if not r.get("region_id"):
            continue
        mag = r.get("magnitude")
        severe = isinstance(mag, (int, float)) and mag >= MAGNITUDE_SEVERE
        out.setdefault(r["region_id"], []).append(
            _hazard(
                "usgs",
                "earthquake",
                severe,
                _recent(_parse_time(r.get("time")), now),
                r.get("url") or r.get("id"),
            )
        )
    return out, doc.get("data_date") or ""


def eonet_hazards(out_dir: Path, now: datetime):
    doc = json.loads((out_dir / "eonet.json").read_text(encoding="utf-8"))
    out: dict[str, list] = {}
    for r in doc.get("records") or []:
        if not r.get("region_id"):
            continue
        out.setdefault(r["region_id"], []).append(
            _hazard(
                "eonet",
                EONET_TYPE.get(r.get("category"), "other"),
                False,  # EONET has no severity
                _recent(_parse_time(r.get("date")), now),
                r.get("link") or r.get("id"),
            )
        )
    return out, doc.get("data_date") or ""


def flood_hazards(out_dir: Path, now: datetime):
    doc = json.loads((out_dir / "flood_signals.json").read_text(encoding="utf-8"))
    first, last = now.date(), (now + timedelta(hours=FLOOD_HOURS)).date()
    out: dict[str, list] = {}
    for s in doc.get("signals") or []:
        if not s.get("region_id") or s.get("level") not in ("high", "elevated"):
            continue
        peak = _parse_date(s.get("peak_date"))
        out.setdefault(s["region_id"], []).append(
            _hazard(
                "flood",
                "flood",
                s.get("level") == "high",
                peak is not None and first <= peak <= last,
                s.get("id"),
            )
        )
    return out, doc.get("data_date") or ""


READERS = {
    "cap": cap_hazards,
    "gdacs": gdacs_hazards,
    "usgs": usgs_hazards,
    "eonet": eonet_hazards,
    "flood": flood_hazards,
}


def _figure(value, period, source, data_date="") -> dict:
    return {"value": value, "period": period, "source": source, "data_date": data_date}


def hapi_people(people_dir: Path) -> tuple[dict, str]:
    """{region id: {in_need, ipc3, population}} from people/<ISO3>.json.

    Raises if there are none."""
    files = sorted(
        p for p in people_dir.glob("*.json") if re.fullmatch(r"[A-Z]{3}", p.stem)
    )
    if not files:
        raise FileNotFoundError("no people/<ISO3>.json files")
    out: dict[str, dict] = {}
    dates = []
    for path in files:
        doc = _read(path)
        if not isinstance(doc, dict):
            continue
        for region in doc.get("regions") or []:
            figs = {}
            pin = region.get("people_in_need") or {}
            if isinstance(pin.get("value"), (int, float)):
                figs["in_need"] = (pin["value"], pin)
            ipc = region.get("ipc") or {}
            phases = ipc.get("phases") or {}
            values = [
                phases[k]
                for k in IPC3_PHASES
                if isinstance(phases.get(k), (int, float))
            ]
            if values:
                figs["ipc3"] = (sum(values), ipc)
            pop = region.get("population") or {}
            if isinstance(pop.get("value"), (int, float)):
                figs["population"] = (pop["value"], pop)
            for group, (value, fig) in figs.items():
                dates.append(fig.get("data_date") or "")
                for rid in region.get("region_ids") or []:
                    people = out.setdefault(rid, {})
                    if group in people:
                        # Two HAPI areas on one region: the region holds both.
                        people[group]["value"] += value
                        continue
                    people[group] = _figure(
                        value,
                        fig.get("reference_period") or {},
                        fig.get("source") or "HDX HAPI",
                        fig.get("data_date") or "",
                    )
    return out, max(dates, default="")


def idmc_people(people_dir: Path, now: datetime) -> tuple[dict, str]:
    """{region id: {displaced}}: IDMC figures of the last DISPLACED_DAYS days."""
    doc = json.loads((people_dir / "idmc.json").read_text(encoding="utf-8"))
    today = now.date()
    since = today - timedelta(days=DISPLACED_DAYS)
    period = {"start": since.isoformat(), "end": today.isoformat()}
    out: dict[str, dict] = {}
    for f in doc.get("features") or []:
        p = f.get("properties") or {}
        when = _parse_date(p.get("displacement_date"))
        figure = p.get("figure")
        if (
            not p.get("region_id")
            or when is None
            or not since <= when <= today
            or not isinstance(figure, (int, float))
        ):
            continue
        people = out.setdefault(p["region_id"], {})
        fig = people.setdefault(
            "displaced", _figure(0, period, p.get("source") or "IDMC", "")
        )
        fig["value"] += figure
        fig["data_date"] = max(fig["data_date"], p.get("data_date") or "")
    summary = doc.get("summary") or {}
    return out, summary.get("data_date") or doc.get("generated") or ""


def build_situation(out_dir: Path, now: datetime) -> dict:
    """The situation document (not written)."""
    sources = []
    hazards: dict[str, list] = {}
    for spec in HAZARD_SOURCES:
        entry = dict(spec, group="hazard", available=False, data_date="")
        reader = READERS.get(spec["id"])
        if reader is not None:
            try:
                found, data_date = reader(out_dir, now)
                entry.update(available=True, data_date=data_date or "")
                for rid, items in found.items():
                    hazards.setdefault(rid, []).extend(items)
            except Exception:  # noqa: BLE001 - a missing source is data
                pass
        sources.append(entry)

    people: dict[str, dict] = {}
    people_dir = out_dir / "people"
    for spec in PEOPLE_SOURCES:
        entry = dict(spec, group="people", available=False, data_date="")
        try:
            if spec["id"] == "hapi":
                found, data_date = hapi_people(people_dir)
            else:
                found, data_date = idmc_people(people_dir, now)
            entry.update(available=True, data_date=data_date or "")
            for rid, figs in found.items():
                people.setdefault(rid, {}).update(figs)
        except Exception:  # noqa: BLE001 - a missing source is data
            pass
        sources.append(entry)

    index = {r["id"]: r for r in (_read(INDEX) or {}).get("regions", [])}
    countries = _read(COUNTRIES) or {}
    regions = {}
    for rid in sorted(set(hazards) | set(people)):
        meta = index.get(rid, {})
        cc = meta.get("cc") or rid.split("-")[0]
        regions[rid] = {
            "country_code": cc,
            "country": (countries.get(cc) or {}).get("name", ""),
            "region": meta.get("name", ""),
            "people": people.get(rid, {}),
            "hazards": hazards.get(rid, []),
        }
    return {
        "generated": _iso(now),
        "rules": {
            "active_hours": ACTIVE_HOURS,
            "flood_hours": FLOOD_HOURS,
            "displaced_days": DISPLACED_DAYS,
            "magnitude_severe": MAGNITUDE_SEVERE,
        },
        "sources": sources,
        "regions": regions,
    }


def count(
    situation: dict,
    hazard_sources,
    group: str,
    hazard_type: str | None = None,
) -> dict:
    """People of one group in regions with an active severe hazard.

    hazard_sources: source ids to look at, for example ["cap"] or ["gdacs"].
    group: "in_need", "ipc3", "displaced" or "population".
    hazard_type: one of HAZARD_TYPES or None for all.

    Returns total (each region once), by_type (a region counts once in each of
    its types), by_country, group_total (the group's figure over every region
    that has one, hazard or not) and regions: every region with a matching
    hazard, with its value or no_data true. Regions without a figure are
    listed, never counted.
    """
    wanted = set(hazard_sources)
    total, by_type, by_country, group_total, listed = 0, {}, {}, 0, []
    for rid, region in sorted((situation.get("regions") or {}).items()):
        fig = (region.get("people") or {}).get(group)
        value = fig.get("value") if isinstance(fig, dict) else None
        if isinstance(value, (int, float)):
            group_total += value
        else:
            value = None
        types = sorted(
            {
                h["type"]
                for h in region.get("hazards") or []
                if h.get("source") in wanted
                and h.get("active") is True
                and h.get("severe") is True
                and (hazard_type is None or h.get("type") == hazard_type)
            }
        )
        if not types:
            continue
        listed.append(
            {
                "region_id": rid,
                "country_code": region.get("country_code", ""),
                "types": types,
                "value": value,
                "no_data": value is None,
            }
        )
        if value is None:
            continue
        total += value
        cc = region.get("country_code", "")
        by_country[cc] = by_country.get(cc, 0) + value
        for t in types:
            by_type[t] = by_type.get(t, 0) + value
    return {
        "total": total,
        "by_type": by_type,
        "by_country": by_country,
        "group_total": group_total,
        "regions": listed,
    }


def build(out_dir: Path, now: datetime) -> dict:
    """Write situation.json and return the status entry. Never raises."""
    status = {
        "ok": False,
        "error": None,
        "regions": 0,
        "regions_with_people": 0,
        "regions_with_active_severe_hazard": 0,
        "sources_available": [],
    }
    try:
        doc = build_situation(out_dir, now)
        regions = doc["regions"].values()
        status.update(
            regions=len(doc["regions"]),
            regions_with_people=sum(1 for r in regions if r["people"]),
            regions_with_active_severe_hazard=sum(
                1
                for r in regions
                if any(h["active"] and h["severe"] for h in r["hazards"])
            ),
            sources_available=[s["id"] for s in doc["sources"] if s["available"]],
        )
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / OUT_FILE).write_text(
            json.dumps(doc, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
        status["ok"] = True
    except Exception as exc:  # noqa: BLE001 - never stops the build
        status["error"] = f"{type(exc).__name__}: {exc}"[:300]
    return status
