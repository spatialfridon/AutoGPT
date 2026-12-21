"""Place CAP areas on first-level regions (Natural Earth admin-1).

Each CAP area is placed in one of four ways (docs/design/capf-map.md,
"Alert areas"):

- ``outline``: the authority gave a polygon or circle; that shape is drawn.
- ``code``: a geocode whose valueName is a region scheme (ISO 3166-2, HASC,
  FIPS or NUTS) has a value that is a known region code of the alert's
  country. Other schemes (SAME, UGC, warning cells, postcodes) never match.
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
PCODES = Path(__file__).with_name("admin1_pcodes.json")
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
PUNCT_SPLIT = re.compile(r"\s*[,;/]\s*")
WORD_SPLIT = re.compile(r"\s+(?:and|und|et|y|i)\s+", re.I)


# Geocode schemes whose values are first-level region codes. Others (SAME, UGC,
# WARNCELLID, postcodes, national cell or district ids ...) must never match a
# region code by accident, for example a numeric district id equal to a FIPS
# region number.
REGION_SCHEMES = re.compile(
    r"iso[ _-]?3166|iso\.org/iso/country_codes|\bhasc\b|\bfips\b|\bnuts ?[12]?\b",
    re.I,
)


def is_region_scheme(value_name: str) -> bool:
    """True if a CAP geocode valueName names a region code scheme we index
    (ISO 3166-2, HASC, FIPS or NUTS)."""
    return bool(REGION_SCHEMES.search(value_name or ""))


def is_region_code(cc: str, geocode: dict) -> bool:
    """A geocode may be matched to a region code: its scheme is a region
    scheme, or its value is written as an ISO 3166-2 code of the alert's own
    country (for example "DE-BY"), which no cell or postcode scheme uses."""
    if is_region_scheme(geocode.get("name", "")):
        return True
    value = (geocode.get("value") or "").strip().upper()
    return bool(cc) and bool(re.fullmatch(rf"{re.escape(cc)}-[A-Z0-9]{{1,3}}", value))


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
        """Region ids for an area name, or [] if any part is unknown or unclear.

        Lists are split on punctuation first and on list words ("and", "und",
        "et", "y", "i") only inside a part that is not itself a region name, so
        "Castilla y León" stays one region."""
        whole = self._one(cc, name)
        if whole:
            return [whole]
        parts = [p for p in PUNCT_SPLIT.split(name or "") if normalize(p)]
        found = []
        for part in parts:
            rid = self._one(cc, part)
            if rid:
                found.append(rid)
                continue
            words = [w for w in WORD_SPLIT.split(part) if normalize(w)]
            if len(words) < 2:
                return []
            for word in words:
                rid = self._one(cc, word)
                if not rid:
                    return []
                found.append(rid)
        if len(found) < 2:
            return []
        return sorted(set(found))

    def place(self, cc: str, area: dict) -> dict:
        """How one CAP area is placed: {"match": ..., "region_ids": [...]}."""
        cc = (cc or "").upper()
        if area.get("has_shape"):
            return {"match": "outline", "region_ids": []}
        ids = []
        for geocode in area.get("geocodes", []):
            if not is_region_code(cc, geocode):
                continue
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


@lru_cache(maxsize=1)
def default_pcodes() -> dict:
    """HDX COD-AB P-codes per region id and boundary set per country
    (built by cap_alerts.build_pcodes). Empty if the file is missing."""
    if not PCODES.exists():
        return {"source": {}, "data_date": "", "regions": {}, "countries": {}}
    return json.loads(PCODES.read_text(encoding="utf-8"))


def _worse(a: str | None, b: str) -> str:
    if a is None:
        return b
    return a if SEVERITY_ORDER.index(a) <= SEVERITY_ORDER.index(b) else b


def summaries(
    features: list[dict], index: RegionIndex, pcodes: dict | None = None
) -> dict:
    """Highest severity and alert count per region and per country, with the
    region's P-code where one is known."""
    pcode_of = (pcodes or {}).get("regions", {})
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
        if rid in pcode_of:
            r["pcode"] = pcode_of[rid]["pcode"]
    return {"regions": regions, "countries": countries}


def match_share_by_country(features: list[dict]) -> dict[str, float]:
    """Share of alerts per country placed on the map by an outline or at least
    one region (not "somewhere in this country")."""
    totals: dict[str, int] = {}
    placed: dict[str, int] = {}
    for f in features:
        p = f["properties"]
        cc = p.get("country_code", "")
        totals[cc] = totals.get(cc, 0) + 1
        if p.get("placement") != "none":
            placed[cc] = placed.get(cc, 0) + 1
    return {cc: round(placed.get(cc, 0) / n, 3) for cc, n in sorted(totals.items())}


def boundary_set_by_country(countries, pcodes: dict) -> dict[str, str]:
    """Which region set gives each country its place codes: "cod-ab" (HDX
    P-codes attached) or "natural-earth" (Natural Earth codes only)."""
    known = pcodes.get("countries", {})
    return {
        cc: known.get(cc, {}).get("boundary_set", "natural-earth")
        for cc in sorted(countries)
    }
