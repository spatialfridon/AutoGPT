"""Build the static boundary files for region shading from Natural Earth.

Natural Earth (https://www.naturalearthdata.com/) is in the public domain. We
still credit it on the page, the About page and in the README.

Inputs (download once, not needed at build time):
  ne_10m_admin_1_states_provinces.geojson and ne_50m_admin_0_countries.geojson
  from https://github.com/nvkelso/natural-earth-vector/tree/master/geojson

Usage:
  python -m cap_alerts.build_boundaries ADMIN1.geojson ADMIN0.geojson
  python -m cap_alerts.build_boundaries --apply-overrides

Natural Earth draws de facto borders. Zarzari follows the UN General Assembly
resolution 68/262 and ISO 3166 instead where they differ (COUNTRY_OVERRIDES):
Crimea and Sevastopol are part of Ukraine. --apply-overrides applies this to
the committed files without the Natural Earth downloads.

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
# Regions whose country differs from Natural Earth's de facto assignment
# (UN General Assembly resolution 68/262, ISO 3166-2:UA).
COUNTRY_OVERRIDES = {"UA-43": "UA", "UA-40": "UA"}
# Country polygons that move with them: (from, to, lon/lat box of the area).
POLYGON_MOVES = [("RU", "UA", (32.2, 44.2, 36.8, 46.3))]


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


def _inside(polygon, box):
    """True when the outer ring of a polygon lies inside the lon/lat box."""
    west, south, east, north = box
    return all(west <= x <= east and south <= y <= north for x, y in polygon[0])


def apply_overrides(regions, countries, index):
    """Apply COUNTRY_OVERRIDES and POLYGON_MOVES in place."""
    for item in list(regions) + list(index):
        props = item.get("properties", item)
        if props.get("id") in COUNTRY_OVERRIDES:
            props["cc"] = COUNTRY_OVERRIDES[props["id"]]
    by_cc = {f["properties"]["cc"]: f for f in countries}
    for src, dst, box in POLYGON_MOVES:
        if src not in by_cc or dst not in by_cc:
            continue
        geoms = [by_cc[src]["geometry"], by_cc[dst]["geometry"]]
        for g in geoms:
            if g["type"] == "Polygon":
                g["type"], g["coordinates"] = "MultiPolygon", [g["coordinates"]]
        moved = [p for p in geoms[0]["coordinates"] if _inside(p, box)]
        geoms[0]["coordinates"] = [
            p for p in geoms[0]["coordinates"] if not _inside(p, box)
        ]
        geoms[1]["coordinates"].extend(moved)
        if moved:
            _merge_parts(geoms[1])


def _merge_parts(geometry):
    """Join touching parts so no old border line is left between them.

    Uses shapely when it is installed (pip install shapely); without it the
    moved parts stay separate polygons of the same country.
    """
    try:
        from shapely.geometry import mapping, shape
        from shapely.geometry.polygon import orient
        from shapely.ops import unary_union
    except ImportError:
        return
    gap = 0.02  # degrees: closes slivers between separately simplified edges
    merged = unary_union(list(shape(geometry).geoms))
    merged = merged.buffer(gap, join_style="mitre").buffer(-gap, join_style="mitre")
    merged = merged.simplify(ADMIN0_TOLERANCE / 5)
    parts = [merged] if merged.geom_type == "Polygon" else list(merged.geoms)
    # Outer rings counter-clockwise (RFC 7946), so a map line offset to the
    # right of the ring lies outside the country.
    parts = [orient(part, 1.0) for part in parts]
    geometry["type"] = "MultiPolygon"
    geometry["coordinates"] = [
        [[[round(x, 3), round(y, 3)] for x, y in ring] for ring in poly]
        for poly in (mapping(part)["coordinates"] for part in parts)
    ]


def _write(regions, countries, index, note):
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


def _apply_to_committed():
    out = ROOT / "site" / "boundaries"
    a1 = json.loads((out / "admin1.geojson").read_text(encoding="utf-8"))
    a0 = json.loads((out / "admin0.geojson").read_text(encoding="utf-8"))
    ix_path = ROOT / "cap_alerts" / "admin1_index.json"
    ix = json.loads(ix_path.read_text(encoding="utf-8"))
    apply_overrides(a1["features"], a0["features"], ix["regions"])
    _write(a1["features"], a0["features"], ix["regions"], a1["source"])
    print("applied country overrides to the committed boundary files")
    return 0


def region_id(p):
    iso = (p.get("iso_3166_2") or "").strip()
    return iso if iso and not iso.endswith("~") else p["adm1_code"]


def main(argv):
    if argv[1:] == ["--apply-overrides"]:
        return _apply_to_committed()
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

    apply_overrides(regions, countries, index)
    note = "Natural Earth (public domain), simplified for capF"
    _write(regions, countries, index, note)
    print(f"{len(regions)} regions, {len(countries)} countries")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
