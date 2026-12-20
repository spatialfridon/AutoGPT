"""Build the static boundary files for region shading from Natural Earth.

Natural Earth (https://www.naturalearthdata.com/) is in the public domain. We
still credit it on the page, the About page and in the README.

Inputs (download once, not needed at build time):
  ne_10m_admin_1_states_provinces.geojson and ne_50m_admin_0_countries.geojson
  from https://github.com/nvkelso/natural-earth-vector/tree/master/geojson

Usage:
  python -m cap_alerts.build_boundaries ADMIN1.geojson ADMIN0.geojson

Writes (committed, they change only when the source version changes):
  site/boundaries/admin1.geojson   simplified first-level regions (map)
  site/boundaries/admin0.geojson   simplified countries (world view)
  cap_alerts/admin1_index.json     codes and names per region (matching)
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN1_TOLERANCE = 0.02  # degrees, about 2 km
ADMIN0_TOLERANCE = 0.05
MIN_BOX = {"admin1": 0.0004, "admin0": 0.01}  # drop specks (square degrees)


def _rdp(points, eps):
    """Ramer-Douglas-Peucker simplification (iterative)."""
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        start, end = stack.pop()
        (x1, y1), (x2, y2) = points[start], points[end]
        dx, dy = x2 - x1, y2 - y1
        norm = (dx * dx + dy * dy) ** 0.5
        best, index = 0.0, None
        for i in range(start + 1, end):
            x, y = points[i]
            if norm:
                d = abs(dy * x - dx * y + x2 * y1 - y2 * x1) / norm
            else:
                d = ((x - x1) ** 2 + (y - y1) ** 2) ** 0.5
            if d > best:
                best, index = d, i
        if index is not None and best > eps:
            keep[index] = True
            stack.append((start, index))
            stack.append((index, end))
    return [p for p, k in zip(points, keep) if k]


def _ring(ring, eps):
    out = [[round(x, 3), round(y, 3)] for x, y in _rdp(ring, eps)]
    if out[0] != out[-1]:
        out.append(out[0])
    return out if len(out) >= 4 else None


def simplify(geometry, eps, min_box):
    polygons = geometry["coordinates"]
    if geometry["type"] == "Polygon":
        polygons = [polygons]
    result = []
    for polygon in polygons:
        outer = _ring(polygon[0], eps)
        if not outer:
            continue
        xs = [c[0] for c in outer]
        ys = [c[1] for c in outer]
        if (max(xs) - min(xs)) * (max(ys) - min(ys)) < min_box:
            continue
        holes = [h for h in (_ring(r, eps) for r in polygon[1:]) if h]
        result.append([outer] + holes)
    if not result:
        return None
    return {"type": "MultiPolygon", "coordinates": result}


def _names(p):
    names = [p.get("name"), p.get("name_en"), p.get("gn_name"), p.get("woe_name")]
    for key in ("name_alt", "name_local"):
        names += (p.get(key) or "").split("|")
    return sorted({n.strip() for n in names if n and n.strip()})


def _codes(p):
    codes = [p.get("iso_3166_2"), p.get("code_hasc"), p.get("fips"), p.get("adm1_code")]
    return sorted({c.strip() for c in codes if c and c.strip() and c.strip() != "-99"})


def region_id(p):
    iso = (p.get("iso_3166_2") or "").strip()
    return iso if iso and not iso.endswith("~") else p["adm1_code"]


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    admin1 = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    admin0 = json.loads(Path(argv[2]).read_text(encoding="utf-8"))

    regions, index, seen = [], [], set()
    for f in admin1["features"]:
        p = f["properties"]
        cc = (p.get("iso_a2") or "").upper()
        rid = region_id(p)
        if len(cc) != 2 or rid in seen:
            continue
        seen.add(rid)
        geometry = simplify(f["geometry"], ADMIN1_TOLERANCE, MIN_BOX["admin1"])
        if geometry is None:
            continue
        name = p.get("name_en") or p.get("name")
        lon, lat = p.get("longitude"), p.get("latitude")
        props = {"id": rid, "cc": cc, "name": name}
        if lon is not None and lat is not None:
            props["lon"], props["lat"] = round(lon, 3), round(lat, 3)
        regions.append({"type": "Feature", "properties": props, "geometry": geometry})
        index.append(
            {
                "id": rid,
                "cc": cc,
                "name": name,
                "type": p.get("type_en") or "",
                "names": _names(p),
                "codes": _codes(p),
            }
        )

    countries = []
    for f in admin0["features"]:
        p = f["properties"]
        cc = (p.get("ISO_A2_EH") or p.get("ISO_A2") or "").upper()
        if len(cc) != 2 or cc == "-9":
            continue
        geometry = simplify(f["geometry"], ADMIN0_TOLERANCE, MIN_BOX["admin0"])
        if geometry is None:
            continue
        countries.append(
            {
                "type": "Feature",
                "properties": {"cc": cc, "name": p["NAME"]},
                "geometry": geometry,
            }
        )

    note = "Natural Earth (public domain), simplified for capF"
    out = ROOT / "site" / "boundaries"
    out.mkdir(parents=True, exist_ok=True)
    for name, features in (("admin1", regions), ("admin0", countries)):
        (out / f"{name}.geojson").write_text(
            json.dumps(
                {"type": "FeatureCollection", "source": note, "features": features},
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
    (ROOT / "cap_alerts" / "admin1_index.json").write_text(
        json.dumps(
            {"source": note, "regions": index},
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    print(f"{len(regions)} regions, {len(countries)} countries")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
