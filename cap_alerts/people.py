"""Build per-country people data files from HDX HAPI, joined to regions by P-code.

Runs weekly (workflow people-data). For every admin-1 area HDX HAPI publishes,
it keeps the newest figure of each kind:

- baseline population (all genders, all ages),
- people in need (intersectoral, total),
- people in IPC food security phases (current analysis),

and joins the area to our regions by its admin-1 P-code. Every figure keeps its
source, dataset, provider, licence and reference period. Missing data stays
missing: nothing is estimated or filled in.

The HAPI app identifier is read from the HAPI_APP_IDENTIFIER environment
variable. It is never written to any file or log line.

Usage: python -m cap_alerts.people --out people
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import requests

from . import USER_AGENT
from .regions import default_pcodes

log = logging.getLogger(__name__)

HAPI = "https://hapi.humdata.org/api/v2"
HDX_PACKAGE = "https://data.humdata.org/api/action/package_show"
SOURCE = "HDX HAPI"
SOURCE_URL = "https://hapi.humdata.org/docs"
PAGE = 10000  # HAPI returns at most 10,000 rows per call
PAUSE = 1.0  # seconds between calls: HAPI asks for about one request a second
TIMEOUT = 90
# HDX licence ids that allow us to republish the figures with attribution.
OPEN_LICENCES = {
    "cc-by",
    "cc-by-igo",
    "cc-by-sa",
    "cc0",
    "odc-by",
    "odc-odbl",
    "odc-pddl",
    "other-pd-nr",
}
IPC_PHASES = ("3", "4", "5", "3+")
# name in our files -> (HAPI path, fixed query)
QUERIES = {
    "population": (
        "geography-infrastructure/baseline-population",
        {"admin_level": 1, "gender": "all", "age_range": "all"},
    ),
    "people_in_need": (
        "affected-people/humanitarian-needs",
        {"admin_level": 1, "sector_code": "Intersectoral", "population_status": "INN"},
    ),
    "ipc": (
        "food-security-nutrition-poverty/food-security",
        {"admin_level": 1, "ipc_type": "current"},
    ),
}

GetJson = Callable[[str, dict], dict]


class SourceError(RuntimeError):
    """A failed call. The message never holds the request address or its query."""


def http_json() -> GetJson:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT

    def get(url: str, params: dict) -> dict:
        try:
            resp = session.get(url, params=params, timeout=TIMEOUT)
        except requests.RequestException as exc:
            # The exception text holds the full address with the identifier.
            raise SourceError(f"{type(exc).__name__} calling {url}") from None
        if resp.status_code != 200:
            raise SourceError(f"HTTP {resp.status_code} from {url}")
        try:
            return resp.json()
        except ValueError:
            raise SourceError(f"response from {url} is not JSON") from None

    return get


def fetch_all(
    get: GetJson, path: str, query: dict, app_id: str, sleep=time.sleep
) -> list[dict]:
    """All rows of one HAPI endpoint, page by page."""
    rows: list[dict] = []
    offset = 0
    while True:
        params = dict(query, app_identifier=app_id, output_format="json")
        params.update(limit=PAGE, offset=offset)
        page = get(f"{HAPI}/{path}", params).get("data", [])
        rows.extend(page)
        sleep(PAUSE)
        if len(page) < PAGE:
            return rows
        offset += PAGE


def period(row: dict) -> dict:
    return {
        "start": (row.get("reference_period_start") or "")[:10],
        "end": (row.get("reference_period_end") or "")[:10],
    }


def newest(rows: list[dict]) -> dict[str, list[dict]]:
    """Rows of the newest reference period for each admin-1 code."""
    by_code: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        if r.get("admin1_code"):
            by_code[r["admin1_code"]].append(r)
    out = {}
    for code, group in by_code.items():
        latest = max(r.get("reference_period_start") or "" for r in group)
        out[code] = [
            r for r in group if (r.get("reference_period_start") or "") == latest
        ]
    return out


def is_total(row: dict) -> bool:
    return (row.get("category") or "total").strip().lower() == "total"


def figures(rows_by_kind: dict[str, list[dict]]) -> dict[str, dict[str, dict]]:
    """{admin-1 code: {kind: figure}} from the raw rows of each kind."""
    out: dict[str, dict[str, dict]] = defaultdict(dict)
    for code, rows in newest(rows_by_kind.get("population", [])).items():
        values = [r["population"] for r in rows if r.get("population") is not None]
        if len(values) == 1:
            out[code]["population"] = _figure(rows[0], value=values[0])
    for code, rows in newest(rows_by_kind.get("people_in_need", [])).items():
        values = [r for r in rows if is_total(r) and r.get("population") is not None]
        if len(values) == 1:
            out[code]["people_in_need"] = _figure(
                values[0], value=values[0]["population"]
            )
    for code, rows in newest(rows_by_kind.get("ipc", [])).items():
        phases = {
            r["ipc_phase"]: r["population_in_phase"]
            for r in rows
            if r.get("ipc_phase") in IPC_PHASES
            and r.get("population_in_phase") is not None
        }
        if phases:
            analysed = [
                r["population_in_phase"]
                for r in rows
                if r.get("ipc_phase") == "all"
                and r.get("population_in_phase") is not None
            ]
            fig = _figure(rows[0], phases=phases)
            fig["basis"] = "people_per_phase"
            fig["analysis_period"] = fig["reference_period"]
            if analysed:
                fig["population_analysed"] = analysed[0]
            out[code]["ipc"] = fig
    return dict(out)


def _figure(row: dict, **values) -> dict:
    fig = dict(values)
    fig["reference_period"] = period(row)
    fig["resource_hdx_id"] = row.get("resource_hdx_id", "")
    return fig


def dataset_info(
    get: GetJson, resource_ids: set[str], app_id: str, sleep=time.sleep
) -> dict[str, dict]:
    """Dataset title, provider, link, licence and update date for each resource."""
    info: dict[str, dict] = {}
    licences: dict[str, tuple[str, str]] = {}
    for rid in sorted(resource_ids):
        rows = get(
            f"{HAPI}/metadata/resource",
            {"resource_hdx_id": rid, "app_identifier": app_id, "output_format": "json"},
        ).get("data", [])
        sleep(PAUSE)
        if not rows:
            continue
        r = rows[0]
        ds = r.get("dataset_hdx_id", "")
        if ds and ds not in licences:
            pkg = get(HDX_PACKAGE, {"id": ds}).get("result", {})
            licences[ds] = (pkg.get("license_id", ""), pkg.get("license_title", ""))
            sleep(PAUSE)
        lic_id, lic_title = licences.get(ds, ("", ""))
        info[rid] = {
            "dataset": r.get("dataset_hdx_title", ""),
            "provider": r.get("dataset_hdx_provider_name", ""),
            "dataset_url": r.get("dataset_hdx_link", ""),
            "licence": lic_title or lic_id,
            "licence_id": lic_id,
            "data_date": (r.get("update_date") or "")[:10],
        }
    return info


def pcode_index(pcodes: dict) -> dict[str, list[str]]:
    """Admin-1 P-code (legacy or v2) -> our region ids."""
    index: dict[str, list[str]] = defaultdict(list)
    for region_id, row in pcodes["regions"].items():
        if row.get("admin_level") != 1:
            continue
        for code in {row.get("pcode"), row.get("pcode_v2")}:
            if code:
                index[code].append(region_id)
    return {k: sorted(v) for k, v in index.items()}


def build_people(
    out_dir: Path,
    app_id: str,
    get: GetJson | None = None,
    now: datetime | None = None,
    pcodes: dict | None = None,
    sleep=time.sleep,
) -> dict:
    """Fetch, join and write people/<ISO3>.json and people/summary.json."""
    if not app_id:
        raise SourceError("HAPI_APP_IDENTIFIER is not set")
    get = get or http_json()
    now = now or datetime.now(timezone.utc)
    pcodes = pcodes or default_pcodes()
    index = pcode_index(pcodes)

    raw = {k: fetch_all(get, p, q, app_id, sleep) for k, (p, q) in QUERIES.items()}
    figs = figures(raw)
    meta = dataset_info(
        get,
        {f["resource_hdx_id"] for kinds in figs.values() for f in kinds.values()},
        app_id,
        sleep,
    )
    names, countries = {}, {}
    for rows in raw.values():
        for r in rows:
            if r.get("admin1_code"):
                names.setdefault(r["admin1_code"], r.get("admin1_name", ""))
                countries.setdefault(r["admin1_code"], r.get("location_code", ""))

    skipped_licence: set[str] = set()
    files: dict[str, dict] = {}
    for code in sorted(figs):
        kinds = {}
        for kind, fig in figs[code].items():
            m = meta.get(fig.pop("resource_hdx_id"))
            if m is None or m["licence_id"] not in OPEN_LICENCES:
                skipped_licence.add(m["dataset"] if m else "unknown dataset")
                continue
            fig.update(
                source=SOURCE, **{k: v for k, v in m.items() if k != "licence_id"}
            )
            kinds[kind] = fig
        if not kinds:
            continue
        iso3 = countries[code]
        f = files.setdefault(
            iso3,
            {
                "country": iso3,
                "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "source": SOURCE,
                "source_url": SOURCE_URL,
                "regions": [],
                "unmatched": [],
            },
        )
        periods = [k["reference_period"] for k in kinds.values()]
        region = {
            "pcode": code,
            "name": names.get(code, ""),
            "region_ids": index.get(code, []),
            "source": SOURCE,
            "reference_period": {
                "start": min(p["start"] for p in periods),
                "end": max(p["end"] for p in periods),
            },
            **kinds,
        }
        if region["region_ids"]:
            f["regions"].append(region)
        else:
            f["unmatched"].append({"pcode": code, "name": region["name"]})

    out_dir.mkdir(parents=True, exist_ok=True)
    summary_countries = {}
    for iso3, f in sorted(files.items()):
        total = len(f["regions"]) + len(f["unmatched"])
        summary_countries[iso3] = {
            "regions": len(f["regions"]),
            "unmatched": len(f["unmatched"]),
            "share_joined": round(len(f["regions"]) / total, 3) if total else 0.0,
        }
        if f["regions"]:
            (out_dir / f"{iso3}.json").write_text(
                json.dumps(f, ensure_ascii=False, separators=(",", ":")),
                encoding="utf-8",
            )
    joined = sum(c["regions"] for c in summary_countries.values())
    unmatched = sum(c["unmatched"] for c in summary_countries.values())
    summary = {
        "source": SOURCE,
        "source_url": SOURCE_URL,
        "generated": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "data_date": max((m["data_date"] for m in meta.values()), default=""),
        "rows_read": {k: len(v) for k, v in raw.items()},
        "records": {
            kind: sum(1 for f in files.values() for r in f["regions"] if kind in r)
            for kind in QUERIES
        },
        "countries": sum(1 for c in summary_countries.values() if c["regions"]),
        "regions_joined": joined,
        "regions_unmatched": unmatched,
        "share_joined": round(joined / (joined + unmatched), 3) if joined else 0.0,
        "datasets_skipped_for_licence": sorted(skipped_licence),
        "by_country": summary_countries,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return summary


def status_block(people_dir: Path) -> dict:
    """The people entry for status.json: the weekly summary, or why it is missing."""
    path = people_dir / "summary.json"
    if not path.is_file():
        return {"source": SOURCE, "ok": False, "error": "no people data in this build"}
    try:
        summary = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"source": SOURCE, "ok": False, "error": "people summary is unreadable"}
    if not isinstance(summary, dict):
        return {"source": SOURCE, "ok": False, "error": "people summary is unreadable"}
    summary.pop("by_country", None)
    summary["ok"] = True
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="people", help="output folder")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        s = build_people(Path(args.out), os.environ.get("HAPI_APP_IDENTIFIER", ""))
    except SourceError as exc:
        log.error("people data failed: %s", exc)
        return 1
    log.info(
        "people data: %s countries, %s regions joined, %s unmatched, records %s",
        s["countries"],
        s["regions_joined"],
        s["regions_unmatched"],
        s["records"],
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
