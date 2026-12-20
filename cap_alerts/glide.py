"""Recent and ongoing disasters from the GLIDE register, joined to countries.

Source: the GLIDEnumber READ API (https://www.glidenumber.net/glide/jsonglideset.jsp),
run by the Asian Disaster Reduction Center (ADRC). One request per weekly run
lists the disasters of the last DAYS days. No key.

GLIDE's API terms ask users to confirm their use to ADRC in writing (status of
that confirmation: docs/research/data-sources.md), and the fields killed,
injured, affected, homeless and destroyedhouses are RESERVED and must never be
published. This module never copies them, nor the free-text comments (taken
from news sources). The GLIDE site states no data licence and discourages
secondary analysis; the owner chose to use it anyway (20 Dec 2026), recorded in
docs/research/data-sources.md.

Each record keeps the GLIDE number, event type, country (ISO3), location name,
event date, a link to its GLIDE page and to ReliefWeb by GLIDE number, source
"GLIDE" and the data date (GLIDE's "Modified" date, else the day of the run).
ReliefWeb is only linked, never read.

Usage: python -m cap_alerts.glide --out people/glide.json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import quote, urlencode

import requests

from . import USER_AGENT
from .regions import default_index

log = logging.getLogger(__name__)

API = "https://www.glidenumber.net/glide/jsonglideset.jsp"
SOURCE = "GLIDE"
CREDIT = "GLIDEnumber (ADRC)"
DAYS = 90
TIMEOUT = 90
RESERVED = {"killed", "injured", "affected", "homeless", "destroyedhouses"}
# Fields copied from GLIDE. Anything else (the reserved fields, comments) is dropped.
KEPT = ("event", "number", "geocode", "location", "magnitude", "duration")
EVENT_TYPES = {
    "AC": "Tech. Disaster",
    "CE": "Complex Emergency",
    "CW": "Cold Wave",
    "DR": "Drought",
    "EC": "Extratropical Cyclone",
    "EP": "Epidemic",
    "EQ": "Earthquake",
    "FA": "Fire",
    "FF": "Flash Flood",
    "FL": "Flood",
    "FR": "Fire",
    "HT": "Heat Wave",
    "IN": "Insect Infestation",
    "LS": "Land Slide",
    "MS": "Mud Slide",
    "OT": "Other",
    "SL": "Slide",
    "SS": "Storm Surge",
    "ST": "Severe Local Storm",
    "TC": "Tropical Cyclone",
    "TO": "Tornado",
    "TS": "Tsunami",
    "VO": "Volcano",
    "VW": "Violent Wind",
    "WF": "Wild Fire",
}

GetText = Callable[[str, dict], str]


class SourceError(RuntimeError):
    """A failed call to GLIDE."""


def http_text() -> GetText:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    def get(url: str, params: dict) -> str:
        try:
            resp = session.get(url, params=params, timeout=TIMEOUT)
        except requests.RequestException as exc:
            raise SourceError(f"{type(exc).__name__} calling {url}") from None
        if resp.status_code != 200:
            raise SourceError(f"HTTP {resp.status_code} from {url}")
        return resp.text

    return get


def query(today: date) -> dict:
    since = today - timedelta(days=DAYS)
    return {
        "fromyear": since.year,
        "frommonth": since.month,
        "fromday": since.day,
        "toyear": today.year,
        "tomonth": today.month,
        "today": today.day,
        "sortby": 5,  # date, country, event
    }


def _str(value) -> str:
    return "" if value is None else str(value).strip()


def _event_date(rec: dict) -> date | None:
    try:
        return date(int(rec["year"]), int(rec["month"]), int(rec["day"]))
    except (KeyError, TypeError, ValueError):
        return None


def glide_url(docid: str) -> str:
    return "https://www.glidenumber.net/glide/public/search/details.jsp?" + urlencode(
        {"glide": docid}
    )


def reliefweb_url(glide_number: str) -> str:
    return "https://reliefweb.int/disaster/" + quote(glide_number.lower())


def parse(text: str, today: date, iso2_of: dict[str, str]) -> list[dict]:
    """Records of the last DAYS days, without any reserved or free-text field.

    Raises ValueError if text is not valid JSON (json.JSONDecodeError is a
    ValueError subclass) or if a reserved field ever ends up in a record. main()
    catches it and reports the source as failed.
    """
    data = json.loads(text)
    rows = data.get("glideset", []) if isinstance(data, dict) else []
    since = today - timedelta(days=DAYS)
    out, seen = [], set()
    for rec in rows:
        if not isinstance(rec, dict):
            continue
        when = _event_date(rec)
        event = _str(rec.get("event"))
        number = _str(rec.get("number"))
        iso3 = _str(rec.get("geocode")).upper()
        if when is None or not (since <= when <= today) or not number or not event:
            continue
        glide_number = _str(rec.get("glidenumber")) or f"{event}-{number}-{iso3}"
        if glide_number in seen:
            continue
        seen.add(glide_number)
        kept = {k: _str(rec.get(k)) for k in KEPT}
        docid = _str(rec.get("docid"))
        modified = _str(rec.get("Modified"))[:10]
        out.append(
            {
                "glide": glide_number,
                "event": event,
                "event_name": EVENT_TYPES.get(event, event),
                "iso3": iso3,
                "country_code": iso2_of.get(iso3),
                "location": kept["location"],
                "magnitude": kept["magnitude"],
                "event_date": when.isoformat(),
                "url": glide_url(docid) if docid else "",
                "reliefweb_url": reliefweb_url(glide_number),
                "source": SOURCE,
                "credit": CREDIT,
                "data_date": modified or today.isoformat(),
            }
        )
    for rec in out:
        leaked = RESERVED & rec.keys()
        if leaked:
            raise ValueError(f"reserved GLIDE fields in output: {sorted(leaked)}")
    return out


def iso2_by_iso3() -> dict[str, str]:
    """ISO3 -> ISO2 for the countries on our map, from the P-code file."""
    from .regions import default_pcodes

    out = {}
    for region_id, row in default_pcodes().get("regions", {}).items():
        code = row.get("pcode_v2") or ""
        if "." in code:
            out.setdefault(code.split(".")[0], region_id.split("-")[0])
    return out


def build_glide(
    out_file: Path,
    get: GetText | None = None,
    now: datetime | None = None,
    iso2_of: dict[str, str] | None = None,
) -> dict:
    get = get or http_text()
    now = now or datetime.now(timezone.utc)
    iso2_of = iso2_by_iso3() if iso2_of is None else iso2_of
    records = parse(get(API, query(now.date())), now.date(), iso2_of)
    joined = sum(1 for r in records if r["country_code"])
    summary = {
        "source": SOURCE,
        "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "days": DAYS,
        "requests": 1,
        "records": len(records),
        "countries": len({r["iso3"] for r in records}),
        "joined": joined,
        "share_joined": round(joined / len(records), 3) if records else 0.0,
        "data_date": max((r["data_date"] for r in records), default=""),
    }
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(
        json.dumps(
            {
                "source": SOURCE,
                "credit": CREDIT,
                "summary": summary,
                "records": records,
            },
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    return summary


def status_block(path: Path) -> dict:
    """The glide entry for status.json: the weekly summary, or why it is missing."""
    try:
        summary = json.loads(path.read_text(encoding="utf-8"))["summary"]
    except FileNotFoundError:
        return {"source": SOURCE, "ok": False, "error": "no GLIDE data in this build"}
    except (OSError, ValueError, KeyError, TypeError):
        return {"source": SOURCE, "ok": False, "error": "GLIDE file is unreadable"}
    if not isinstance(summary, dict):
        return {"source": SOURCE, "ok": False, "error": "GLIDE file is unreadable"}
    return dict(summary, ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="people/glide.json", help="output file")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        s = build_glide(Path(args.out))
    except (SourceError, ValueError) as exc:
        log.error("GLIDE data failed: %s", exc)
        return 1
    log.info(
        "GLIDE: %s records from %s countries, %s joined",
        s["records"],
        s["countries"],
        s["share_joined"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
