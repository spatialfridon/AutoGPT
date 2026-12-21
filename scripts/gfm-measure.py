"""Feasibility measurement for Copernicus GFM observed flood extent (AGPT-94).

Not production code. It answers one question: can a scheduled GitHub job turn one
day of GFM flood rasters into flooded km² per CAP alert map region, without an account,
within about 20 minutes and with a small amount of data?

What it does:
1. Searches the public EODC STAC API (no login) for collection "GFM" items of one
   UTC day, following every result page.
2. Keeps the items whose footprint touches a region with people data.
3. For each kept item, opens the asset "ensemble_flood_extent" (a GeoTIFF on a
   300 km Equi7Grid tile) with HTTP range reads only, picks the overview nearest
   the requested factor, and reads only the windows that cover those regions.
4. Counts flooded pixels (value 1; 0 = no flood, 255 = no data) inside each region
   polygon and converts them to km² with the pixel size of the level read.
5. Prints a JSON report: item counts, bytes read against whole-tile size, HTTP
   requests, overview levels found, runtime, and the regions with most flooding.

Region outlines are site/boundaries/admin1.geojson. "Regions with people data" are
the region_ids in the per-country files of the weekly people-data artifact
(--people DIR, for example a download of artifact "people-data"). Without
--people, every region with a P-code in cap_alerts/admin1_pcodes.json is used,
which is the set people data can be joined to.

Needs (not in requirements.txt, because this is not production code):
    pip install "rasterio>=1.4" requests

Usage:
    python scripts/gfm-measure.py --date 2026-12-19 [--people DIR] [--factor 8]
        [--max-items N] [--all-items] [--out report.json]

By default only items with properties.anomaly_detected true are measured
(--anomaly-only, the set the feasibility figures use); --all-items measures every
item. Two items of the same day over the same tile (two Sentinel-1 passes) are
reduced to the newest one per tile, so a region's km² is not counted twice.

Equi7Grid is an azimuthal equidistant projection, so pixel area is close to, not
exactly, true area (a few per cent off at tile edges). Good enough for a
feasibility check; a real build would say so next to the figure.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
STAC = "https://stac.eodc.eu/api/v1"
COLLECTION = "GFM"
ASSET = "ensemble_flood_extent"
FLOOD, NODATA = 1, 255
BLOCK = 32 * 1024  # bytes per range request; one 512 px block at 160 m is 5-9 KB
USER_AGENT = "cap-alert-map-feasibility-check (GitHub Actions)"

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT

# Totals filled while the script runs.
stats = {"http_requests": 0, "bytes_read": 0, "rate_limit_headers": {}}


def note_rate_limit(resp: requests.Response) -> None:
    for key, value in resp.headers.items():
        if "ratelimit" in key.lower() or key.lower() == "retry-after":
            stats["rate_limit_headers"][key] = value


# --- STAC search -----------------------------------------------------------------


def search_day(day: date, max_items: int | None) -> tuple[list[dict], int]:
    """All GFM items of one UTC day and the number of search requests made."""
    body = {
        "collections": [COLLECTION],
        "datetime": f"{day.isoformat()}T00:00:00Z/{day.isoformat()}T23:59:59Z",
        "limit": 500,
    }
    url, method, items, pages = f"{STAC}/search", "POST", [], 0
    while url:
        if method == "POST":
            resp = session.post(url, json=body, timeout=60)
        else:
            resp = session.get(url, timeout=60)
        pages += 1
        note_rate_limit(resp)
        resp.raise_for_status()
        page = resp.json()
        items.extend(page.get("features", []))
        if max_items and len(items) >= max_items:
            return items[:max_items], pages
        nxt = next(
            (link for link in page.get("links", []) if link.get("rel") == "next"),
            None,
        )
        if not nxt:
            break
        url = nxt["href"]
        method = nxt.get("method", "GET").upper()
        if method == "POST":
            # STAC API paging: merge the new body into the old one only when the
            # link says "merge": true; otherwise the link body replaces it.
            extra = nxt.get("body", {})
            body = {**body, **extra} if nxt.get("merge") else extra
    return items, pages


# --- Regions ---------------------------------------------------------------------


def load_regions(people_dir: Path | None) -> list[dict]:
    """Region features (WGS84) limited to regions with people data, with bboxes."""
    boundaries = json.loads(
        (ROOT / "site" / "boundaries" / "admin1.geojson").read_text(encoding="utf-8")
    )
    if people_dir:
        wanted = set()
        for path in people_dir.glob("*.json"):
            if path.name == "summary.json" or len(path.stem) != 3:
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            for region in data.get("regions", []):
                wanted.update(region.get("region_ids", []))
    else:
        pcodes = json.loads(
            (ROOT / "cap_alerts" / "admin1_pcodes.json").read_text(encoding="utf-8")
        )
        wanted = set(pcodes["regions"])
    regions = []
    for f in boundaries["features"]:
        if f["properties"]["id"] not in wanted:
            continue
        geom = f["geometry"]
        polys = (
            geom["coordinates"]
            if geom["type"] == "MultiPolygon"
            else [geom["coordinates"]]
        )
        # Outer rings are enough: holes lie inside them.
        xs = [p[0] for poly in polys for p in poly[0]]
        ys = [p[1] for poly in polys for p in poly[0]]
        regions.append(
            {
                "id": f["properties"]["id"],
                "name": f["properties"]["name"],
                "geometry": geom,
                "bboxes": region_bboxes(xs, ys),
            }
        )
    return regions


def region_bboxes(xs: list[float], ys: list[float]) -> list[tuple]:
    """One bbox, or two when the region crosses the antimeridian.

    A region with points near both +180 and -180 would otherwise get a bbox that
    spans the whole world and match every item. Such regions (Chukotka, Fiji, ...)
    get one bbox on each side of the antimeridian instead.
    """
    south, north = min(ys), max(ys)
    if max(xs) - min(xs) <= 180:
        return [(min(xs), south, max(xs), north)]
    east = [x for x in xs if x >= 0]
    west = [x for x in xs if x < 0]
    return [(min(east), south, 180.0, north), (-180.0, south, max(west), north)]


def item_bboxes(bbox: list[float]) -> list[tuple]:
    """STAC item bbox as one or two boxes (west > east means it crosses 180°)."""
    if len(bbox) == 6:  # 3D bbox: west, south, low, east, north, high
        bbox = [bbox[0], bbox[1], bbox[3], bbox[4]]
    west, south, east, north = bbox
    if west <= east:
        return [(west, south, east, north)]
    return [(west, south, 180.0, north), (-180.0, south, east, north)]


def overlaps(a, b) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def touches(item_bbox: list[float], region: dict) -> bool:
    return any(overlaps(a, b) for a in item_bboxes(item_bbox) for b in region["bboxes"])


# --- Range-read file for rasterio ------------------------------------------------


class RangeFile:
    """Read-only file over HTTP Range requests, with a block cache and byte count."""

    def __init__(self, url: str):
        self.url = url
        self.pos = 0
        self.cache: dict[int, bytes] = {}
        resp = session.head(url, timeout=60, allow_redirects=True)
        stats["http_requests"] += 1
        note_rate_limit(resp)
        if resp.status_code in (401, 403):
            raise PermissionError(f"HTTP {resp.status_code}: asset needs a login")
        resp.raise_for_status()
        self.size = int(resp.headers["Content-Length"])

    def _block(self, index: int) -> bytes:
        if index not in self.cache:
            start = index * BLOCK
            end = min(start + BLOCK, self.size) - 1
            resp = session.get(
                self.url, headers={"Range": f"bytes={start}-{end}"}, timeout=120
            )
            stats["http_requests"] += 1
            note_rate_limit(resp)
            resp.raise_for_status()
            if resp.status_code != 206:
                raise OSError("server ignored the Range header (whole file sent)")
            self.cache[index] = resp.content
            stats["bytes_read"] += len(resp.content)
        return self.cache[index]

    def read(self, n: int = -1) -> bytes:
        if n is None or n < 0:
            n = self.size - self.pos
        n = max(0, min(n, self.size - self.pos))
        out = bytearray()
        while len(out) < n:
            block = self._block((self.pos + len(out)) // BLOCK)
            offset = (self.pos + len(out)) % BLOCK
            out += block[offset : offset + n - len(out)]
        self.pos += n
        return bytes(out)

    def readinto(self, buffer) -> int:
        data = self.read(len(buffer))
        buffer[: len(data)] = data
        return len(data)

    def seek(self, offset: int, whence: int = 0) -> int:
        base = {0: 0, 1: self.pos, 2: self.size}[whence]
        self.pos = base + offset
        return self.pos

    def tell(self) -> int:
        return self.pos

    def seekable(self) -> bool:
        return True

    def readable(self) -> bool:
        return True

    def close(self) -> None:
        # rasterio closes the handle after each `with rasterio.open(...)`. The
        # script opens the same file twice (overview list, then the chosen
        # level), so the cache is kept: the second open must not fetch the TIFF
        # header again and inflate bytes_read. release() frees it at the end.
        self.pos = 0

    def release(self) -> None:
        self.cache.clear()


# --- Per-item measurement --------------------------------------------------------


def measure_item(item: dict, regions: list[dict], factor: int) -> dict:
    import numpy as np
    import rasterio
    from rasterio.errors import WindowError
    from rasterio.features import geometry_mask
    from rasterio.warp import transform_geom
    from rasterio.windows import Window, from_bounds

    href = item["assets"][ASSET]["href"]
    handle = RangeFile(href)
    result = {"id": item["id"], "tile_bytes": handle.size, "regions": {}}

    def opener(path, mode="rb"):
        if path != href:
            raise FileNotFoundError(path)  # no sidecar files (.ovr, .aux.xml)
        return handle

    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"):
        with rasterio.open(href, opener=opener) as full:
            factors = full.overviews(1)
        result["overviews"] = factors
        level = None  # full resolution
        for i, f in enumerate(factors):
            if f <= factor:
                level = i
        kwargs = {"overview_level": level} if level is not None else {}
        result["read_factor"] = factors[level] if level is not None else 1
        with rasterio.open(href, opener=opener, **kwargs) as src:
            pixel_km2 = abs(src.transform.a * src.transform.e) / 1e6
            whole = Window(0, 0, src.width, src.height)
            for region in regions:
                geom = transform_geom("EPSG:4326", src.crs, region["geometry"])
                coords = [
                    p
                    for poly in (
                        geom["coordinates"]
                        if geom["type"] == "MultiPolygon"
                        else [geom["coordinates"]]
                    )
                    for p in poly[0]
                ]
                xs, ys = [p[0] for p in coords], [p[1] for p in coords]
                win = from_bounds(min(xs), min(ys), max(xs), max(ys), src.transform)
                try:
                    win = win.round_offsets().round_lengths().intersection(whole)
                except WindowError:  # region window does not overlap the tile
                    continue
                if win.width < 1 or win.height < 1:
                    continue
                data = src.read(1, window=win)
                inside = geometry_mask(
                    [geom],
                    out_shape=data.shape,
                    transform=src.window_transform(win),
                    invert=True,
                )
                flooded = int(np.count_nonzero((data == FLOOD) & inside))
                observed = int(np.count_nonzero((data != NODATA) & inside))
                if observed:
                    result["regions"][region["id"]] = {
                        "flooded_km2": round(flooded * pixel_km2, 2),
                        "observed_km2": round(observed * pixel_km2, 2),
                    }
    handle.release()
    return result


# --- Item selection --------------------------------------------------------------


def tile_key(item: dict) -> str:
    """Equi7Grid tile of an item; falls back to the rounded bbox."""
    props = item.get("properties", {})
    for key in ("Equi7Tile", "grid:code", "Equi7_TileID", "equi7:tile", "tile_id"):
        if props.get(key):
            return str(props[key])
    return json.dumps([round(v, 3) for v in item.get("bbox") or []])


def select_items(items: list[dict], anomaly_only: bool) -> list[dict]:
    """Optionally keep only anomaly items, then the newest item per tile."""
    if anomaly_only:
        items = [i for i in items if i.get("properties", {}).get("anomaly_detected")]
    newest: dict[str, dict] = {}
    for item in items:
        key = tile_key(item)
        when = item.get("properties", {}).get("datetime") or ""
        old = newest.get(key)
        if old is None or when > (old.get("properties", {}).get("datetime") or ""):
            newest[key] = item
    return list(newest.values())


# --- Main ------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> dict:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--date",
        default=(datetime.now(timezone.utc).date() - timedelta(days=1)).isoformat(),
        help="UTC day to measure (default: yesterday)",
    )
    parser.add_argument("--people", type=Path, help="people-data artifact folder")
    parser.add_argument(
        "--factor", type=int, default=8, help="overview factor (8 = 160 m pixels)"
    )
    parser.add_argument("--max-items", type=int, help="stop after N items (testing)")
    parser.add_argument(
        "--anomaly-only",
        dest="anomaly_only",
        action="store_true",
        default=True,
        help="measure only items with anomaly_detected true (default)",
    )
    parser.add_argument(
        "--all-items",
        dest="anomaly_only",
        action="store_false",
        help="measure every item, not only anomaly items",
    )
    parser.add_argument("--out", type=Path, help="also write the report here")
    args = parser.parse_args(argv)

    started = time.monotonic()
    regions = load_regions(args.people)
    items, pages = search_day(date.fromisoformat(args.date), args.max_items)
    search_seconds = round(time.monotonic() - started, 1)

    selected = select_items(items, args.anomaly_only)
    kept = []
    for item in selected:
        bbox = item.get("bbox")
        hits = [r for r in regions if bbox and touches(bbox, r)]
        if hits and ASSET in item.get("assets", {}):
            kept.append((item, hits))

    per_item, errors, totals = [], [], {}
    for item, hits in kept:
        try:
            res = measure_item(item, hits, args.factor)
        except Exception as exc:  # report and go on; this is a measurement
            errors.append({"id": item["id"], "error": f"{type(exc).__name__}: {exc}"})
            continue
        per_item.append(res)
        for rid, figs in res["regions"].items():
            t = totals.setdefault(rid, {"flooded_km2": 0.0, "observed_km2": 0.0})
            t["flooded_km2"] += figs["flooded_km2"]
            t["observed_km2"] += figs["observed_km2"]

    runtime = round(time.monotonic() - started, 1)
    flooded = {k: v for k, v in totals.items() if v["flooded_km2"] > 0}
    report = {
        "date": args.date,
        "stac": f"{STAC} collection {COLLECTION}, asset {ASSET}",
        "regions_considered": len(regions),
        "people_source": str(args.people) if args.people else "admin1_pcodes.json",
        "search_pages": pages,
        "search_seconds": search_seconds,
        "items_found": len(items),
        "mode": "anomaly-only" if args.anomaly_only else "all-items",
        "items_selected": len(selected),
        "items_over_people_regions": len(kept),
        "items_measured": len(per_item),
        "item_errors": errors[:20],
        "item_error_count": len(errors),
        "overview_factors_seen": sorted(
            {tuple(r["overviews"]) for r in per_item}, key=len
        ),
        "read_factor": args.factor,
        "whole_tile_bytes": sum(r["tile_bytes"] for r in per_item),
        "bytes_read": stats["bytes_read"],
        "http_requests": stats["http_requests"],
        "rate_limit_headers": stats["rate_limit_headers"],
        "runtime_seconds": runtime,
        "regions_with_observation": len(totals),
        "regions_with_flooding": len(flooded),
        "summary_json_bytes_estimate": len(
            json.dumps(
                {
                    k: [round(v["flooded_km2"], 1), round(v["observed_km2"], 1)]
                    for k, v in flooded.items()
                },
                separators=(",", ":"),
            )
        ),
        "top_regions": sorted(
            (
                {"id": k, **{n: round(x, 1) for n, x in v.items()}}
                for k, v in flooded.items()
            ),
            key=lambda r: -r["flooded_km2"],
        )[:15],
    }
    text = json.dumps(report, indent=1)
    print(text)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    return report


if __name__ == "__main__":
    main(sys.argv[1:])
