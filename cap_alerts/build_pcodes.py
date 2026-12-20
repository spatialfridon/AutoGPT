"""Attach HDX COD-AB P-codes to our first-level regions.

The map keeps its Natural Earth shapes (site/boundaries/). This step only adds
the official P-code of each region where the HDX common operational datasets
have one, so people data (HDX HAPI and others) can be joined by place code.

Source: "Global P-Codes" on HDX (https://data.humdata.org/dataset/global-pcodes),
built from the COD-AB boundaries, licence CC BY-IGO. Input file:
global_pcodes_adm_1_2.csv (download once; not needed at build time).

Usage:
  python -m cap_alerts.build_pcodes global_pcodes_adm_1_2.csv [DATA_DATE]

Writes cap_alerts/admin1_pcodes.json (committed; changes only when the source
changes). A region is matched by name inside its country, first against the
COD admin-1 names, then against admin-2 names (some countries, such as the
Philippines, use regions at COD admin-1 and provinces at admin-2, while
Natural Earth uses provinces).
"""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

from .regions import INDEX, normalize

OUT = Path(__file__).with_name("admin1_pcodes.json")
SOURCE = {
    "name": "HDX Global P-Codes (COD-AB)",
    "url": "https://data.humdata.org/dataset/global-pcodes",
    "licence": "CC BY-IGO 3.0",
    "attribution": "Administrative boundaries P-codes: OCHA, HDX COD-AB",
}
# Countries where at least this share of regions got a P-code use the COD-AB
# region identity; the rest keep Natural Earth codes only.
COD_SHARE = 0.5
LEGACY = re.compile(r"^[A-Z]{2,3}[0-9]+$")


def iso3_by_country(regions: list[dict]) -> dict[str, str]:
    """ISO alpha-3 per alpha-2 code, read from Natural Earth's adm1_code."""
    seen: dict[str, Counter] = {}
    for r in regions:
        for code in r.get("codes", []):
            m = re.match(r"^([A-Z]{3})-\d+$", code)
            if m:
                seen.setdefault(r["cc"].upper(), Counter())[m.group(1)] += 1
    return {cc: c.most_common(1)[0][0] for cc, c in seen.items()}


def read_pcodes(rows) -> dict[tuple[str, str], dict[str, dict]]:
    """{(ISO3, level): {normalized name: row}} for admin levels 1 and 2."""
    out: dict[tuple[str, str], dict[str, dict]] = {}
    for row in rows:
        level = (row.get("Admin Level") or "").strip()
        if level not in ("1", "2"):
            continue
        key = normalize(row.get("Name", ""))
        if not key:
            continue
        names = out.setdefault((row["Location"].strip().upper(), level), {})
        # Two places with the same name in one country cannot be told apart.
        names[key] = None if key in names else row
    return out


def match(regions: list[dict], pcodes: dict, data_date: str) -> dict:
    iso3 = iso3_by_country(regions)
    by_region: dict[str, dict] = {}
    totals: Counter = Counter()
    hits: Counter = Counter()
    for r in regions:
        cc = r["cc"].upper()
        c3 = iso3.get(cc)
        totals[cc] += 1
        if not c3:
            continue
        names = [normalize(n) for n in [r["name"]] + r.get("names", [])]
        for level in ("1", "2"):
            table = pcodes.get((c3, level), {})
            row = next((table[n] for n in names if table.get(n)), None)
            if not row:
                if any(n in table for n in names):
                    # The name is shared by two places at this level: skip
                    # the region rather than guess, and do not try admin-2.
                    break
                continue
            legacy = (row.get("Legacy P-Code") or "").strip()
            by_region[r["id"]] = {
                # The short form (e.g. AF01) that most HDX datasets still
                # use; the new dotted form (AFG.001) when there is none.
                "pcode": legacy if LEGACY.match(legacy) else row["P-Code"].strip(),
                "pcode_v2": row["P-Code"].strip(),
                "admin_level": int(level),
                "name": row["Name"].strip(),
                "valid_from": (row.get("Valid from date") or "").strip(),
            }
            hits[cc] += 1
            break
    countries = {
        cc: {
            "boundary_set": (
                "cod-ab" if hits[cc] / totals[cc] >= COD_SHARE else "natural-earth"
            ),
            "regions": totals[cc],
            "with_pcode": hits[cc],
        }
        for cc in sorted(totals)
    }
    return {
        "source": SOURCE,
        "data_date": data_date,
        "regions": dict(sorted(by_region.items())),
        "countries": countries,
    }


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    csv_path = Path(argv[1])
    data_date = argv[2] if len(argv) > 2 else ""
    regions = json.loads(INDEX.read_text(encoding="utf-8"))["regions"]
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        pcodes = read_pcodes(csv.DictReader(fh))
    result = match(regions, pcodes, data_date)
    OUT.write_text(
        json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    matched = sum(c["with_pcode"] for c in result["countries"].values())
    total = sum(c["regions"] for c in result["countries"].values())
    print(f"{matched} of {total} regions have a P-code; wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
