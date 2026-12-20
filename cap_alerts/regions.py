"""Place CAP areas on first-level regions (Natural Earth admin-1).

Each CAP area is placed in one of four ways (docs/design/capf-map.md,
"Alert areas"):

- ``outline``: the authority gave a polygon or circle; that shape is drawn.
- ``code``: a geocode value is a known region code (ISO 3166-2, HASC, FIPS or
  Natural Earth's own code) of the alert's country.
- ``name``: the area name matches a region name of the alert's country.
- ``none``: none of the above; the map shows it as "somewhere in this country".

Code first, then name. Names are compared without case, accents, punctuation
and generic words such as "oblast" or "province".
"""

from __future__ import annotations

import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

INDEX = Path(__file__).with_name("admin1_index.json")
SEVERITY_ORDER = ["Extreme", "Severe", "Moderate", "Minor", "Unknown"]

# Words that only say what kind of region it is.
GENERIC = {
    "oblast",
    "oblasti",
    "oblast'",
    "province",
    "provincia",
    "provinsi",
    "provinz",
    "region",
    "regione",
    "region's",
    "county",
    "state",
    "district",
    "department",
    "departement",
    "departamento",
    "prefecture",
    "governorate",
    "voivodeship",
    "judet",
    "judetul",
    "kraj",
    "krai",
    "okrug",
    "canton",
    "land",
    "of",
    "the",
    "and",
    "metropolitan",
    "autonomous",
    "republic",
    "oblasty",
    "obl",
}
CITY_TYPES = {
    "municipality",
    "city",
    "metropolitan city",
    "capital city",
    "city county",
}
SPLIT = re.compile(r"\s*(?:[,;/]|\band\b|\bund\b|\bet\b|\by\b|\bi\b)\s*", re.I)


def normalize(name: str) -> str:
    text = unicodedata.normalize("NFKD", name or "")
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    text = re.sub(r"[^0-9a-z]+", " ", text)
    words = [w for w in text.split() if w not in GENERIC]
    return " ".join(words)


class RegionIndex:
    """Codes and names of every first-level region, per country."""

    def __init__(self, regions: list[dict]):
        self.codes: dict[tuple[str, str], str] = {}
        self.names: dict[tuple[str, str], set[str]] = {}
        self.info: dict[str, dict] = {}
        for r in regions:
            cc = r["cc"].upper()
            self.info[r["id"]] = {
                "id": r["id"],
                "cc": cc,
                "name": r["name"],
                "city": (r.get("type") or "").lower() in CITY_TYPES,
            }
            for code in r.get("codes", []):
                self.codes[(cc, code.upper())] = r["id"]
            for name in r.get("names", []) + [r["name"]]:
                key = normalize(name)
                if key:
                    self.names.setdefault((cc, key), set()).add(r["id"])

    def by_code(self, cc: str, value: str) -> str | None:
        value = (value or "").strip().upper()
        if not value:
            return None
        for candidate in (value, f"{cc}-{value}", f"{cc}.{value}"):
            rid = self.codes.get((cc, candidate))
            if rid:
                return rid
        return None

    def _one(self, cc: str, name: str) -> str | None:
        """The one region a name means, or None if unknown or unclear.

        "Kyiv Oblast" and "Kyiv" (the city) share a name: a generic word such as
        "oblast" picks the region, the word "city" picks the city."""
        ids = self.names.get((cc, normalize(name)), set())
        words = set(re.sub(r"[^0-9a-z]+", " ", (name or "").casefold()).split())
        if not ids and "city" in words:
            bare = re.sub(r"\bcity\b", " ", name, flags=re.I)
            ids = self.names.get((cc, normalize(bare)), set())
        if len(ids) == 1:
            return next(iter(ids))
        if len(ids) > 1:
            if "city" in words:
                ids = {i for i in ids if self.info[i]["city"]}
            elif words & GENERIC:
                ids = {i for i in ids if not self.info[i]["city"]}
            if len(ids) == 1:
                return next(iter(ids))
        return None

    def by_name(self, cc: str, name: str) -> list[str]:
        """Region ids for an area name, or [] if any part is unknown or unclear."""
        whole = self._one(cc, name)
        if whole:
            return [whole]
        parts = [p for p in SPLIT.split(name or "") if normalize(p)]
        if len(parts) < 2:
            return []
        found = []
        for part in parts:
            rid = self._one(cc, part)
            if not rid:
                return []
            found.append(rid)
        return sorted(set(found))

    def place(self, cc: str, area: dict) -> dict:
        """How one CAP area is placed: {"match": ..., "region_ids": [...]}."""
        cc = (cc or "").upper()
        if area.get("has_shape"):
            return {"match": "outline", "region_ids": []}
        ids = []
        for geocode in area.get("geocodes", []):
            rid = self.by_code(cc, geocode.get("value", ""))
            if rid and rid not in ids:
                ids.append(rid)
        if ids:
            return {"match": "code", "region_ids": ids}
        ids = self.by_name(cc, area.get("name", ""))
        if ids:
            return {"match": "name", "region_ids": ids}
        return {"match": "none", "region_ids": []}


@lru_cache(maxsize=1)
def default_index() -> RegionIndex:
    data = json.loads(INDEX.read_text(encoding="utf-8"))
    return RegionIndex(data["regions"])


def _worse(a: str | None, b: str) -> str:
    if a is None:
        return b
    return a if SEVERITY_ORDER.index(a) <= SEVERITY_ORDER.index(b) else b


def summaries(features: list[dict], index: RegionIndex) -> dict:
    """Highest severity and alert count per region and per country."""
    regions: dict[str, dict] = {}
    countries: dict[str, dict] = {}
    for f in features:
        p = f["properties"]
        sev = p["severity"] if p["severity"] in SEVERITY_ORDER else "Unknown"
        cc = p.get("country_code", "")
        c = countries.setdefault(
            cc,
            {"severity": None, "alerts": 0, "unplaced": 0, "unplaced_severity": None},
        )
        c["severity"] = _worse(c["severity"], sev)
        c["alerts"] += 1
        if p.get("placement") == "none":
            c["unplaced"] += 1
            c["unplaced_severity"] = _worse(c["unplaced_severity"], sev)
        for rid in sorted({r for a in p.get("areas", []) for r in a["region_ids"]}):
            r = regions.setdefault(rid, {"severity": None, "alerts": 0})
            r["severity"] = _worse(r["severity"], sev)
            r["alerts"] += 1
    for rid, r in regions.items():
        info = index.info.get(rid, {})
        r["name"] = info.get("name", rid)
        r["country_code"] = info.get("cc", "")
    return {"regions": regions, "countries": countries}
