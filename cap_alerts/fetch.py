"""Fetch all official CAP feeds and write the map data.

Writes data/alerts.geojson (one feature per alert), data/areas.geojson (one
feature per CAP area, with how it was placed), data/regions.json (highest
severity and alert count per region and country), data/gdacs.geojson,
data/flood_signals.json, data/situation.json and data/status.json.

Usage: python -m cap_alerts.fetch [--out data] [--sources URL_OR_FILE]

A feed that fails is recorded in status.json and never stops the others.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from urllib.parse import urljoin, urlparse

import feedparser
import requests
from lxml import etree

from . import (
    DEFAULT_SOURCE_LIST,
    USER_AGENT,
    eonet,
    flood,
    gdacs,
    glide,
    idmc,
    situation,
    usgs,
)
from .cap import alert_to_feature, iso, parse_cap, parse_time
from .people import status_block as people_status
from .regions import (
    boundary_set_by_country,
    default_index,
    default_pcodes,
    match_share_by_country,
    summaries,
)
from .sources import Source, official_sources, parse_source_list

log = logging.getLogger("cap_alerts")

WINDOW = timedelta(hours=24)
FEED_TIMEOUT = 45
ALERT_TIMEOUT = 30
RETRIES = 2  # extra attempts after the first, for network errors and 5xx
RETRY_BACKOFF = 2.0  # seconds; doubled after every failed attempt
MAX_ITEMS_PER_FEED = 600
MAX_DOWNLOAD_BYTES = 20 * 1024 * 1024  # largest feed or CAP message read
ACCEPT_FEED = (
    "application/atom+xml, application/rss+xml, application/xml;q=0.9, */*;q=0.5"
)
ACCEPT_CAP = "application/cap+xml, application/xml;q=0.9, text/xml;q=0.8, */*;q=0.5"
COUNTRY_POINTS = Path(__file__).with_name("country_points.json")

# get(url, accept, timeout) -> text. Replaced by a fake in tests.
Getter = Callable[[str, str, int], str]


def http_getter() -> Getter:
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    adapter = requests.adapters.HTTPAdapter(pool_connections=32, pool_maxsize=32)
    session.mount("https://", adapter)
    session.mount("http://", adapter)

    def get(url: str, accept: str, timeout: int) -> str:
        with session.get(
            url, headers={"Accept": accept}, timeout=timeout, stream=True
        ) as resp:
            resp.raise_for_status()
            return decode_xml(read_capped(resp))

    return retrying(get)


class TooLarge(ValueError):
    """A download bigger than MAX_DOWNLOAD_BYTES."""


def read_capped(resp, limit: int | None = None) -> bytes:
    """Read a streamed response body, refusing anything over the size cap.

    Feeds are untrusted and are parsed with huge_tree, so the cap keeps one
    oversized or endless response from using up the build's memory.
    """
    limit = MAX_DOWNLOAD_BYTES if limit is None else limit
    declared = resp.headers.get("Content-Length", "")
    if declared.isdigit() and int(declared) > limit:
        raise TooLarge(f"{declared} bytes is over the {limit} byte limit")
    chunks, size = [], 0
    for chunk in resp.iter_content(chunk_size=65536):
        size += len(chunk)
        if size > limit:
            raise TooLarge(f"over the {limit} byte limit")
        chunks.append(chunk)
    return b"".join(chunks)


# Retried: the connection failed or timed out, or the body broke off midway.
# Not retried: certificate errors, bad URLs, redirect loops, oversized bodies.
TRANSIENT_ERRORS = (
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
    requests.exceptions.ChunkedEncodingError,
    ConnectionError,
    TimeoutError,
)
PERMANENT_ERRORS = (requests.exceptions.SSLError,)


def is_transient(exc: Exception) -> bool:
    """Worth trying again: connection problems, timeouts and server errors."""
    if isinstance(exc, requests.HTTPError):
        status = exc.response.status_code if exc.response is not None else 0
        return status >= 500 or status == 429
    return isinstance(exc, TRANSIENT_ERRORS) and not isinstance(exc, PERMANENT_ERRORS)


def retrying(
    get: Getter,
    retries: int = RETRIES,
    backoff: float = RETRY_BACKOFF,
    sleep: Callable[[float], None] = time.sleep,
) -> Getter:
    """Wrap a getter so transient failures are retried with growing pauses."""

    def wrapped(url: str, accept: str, timeout: int) -> str:
        delay = backoff
        for attempt in range(retries + 1):
            try:
                return get(url, accept, timeout)
            except Exception as exc:
                if attempt == retries or not is_transient(exc):
                    raise
                log.info("retrying %s after %s", url, exc.__class__.__name__)
                sleep(delay)
                delay *= 2
        raise AssertionError("unreachable")

    return wrapped


XML_DECL = re.compile(rb"^\s*<\?xml[^>]*?encoding=[\"']([A-Za-z0-9._-]+)[\"'][^>]*\?>")


CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
BARE_AMP = re.compile(r"&(?!#\d+;|#x[0-9A-Fa-f]+;|[A-Za-z][A-Za-z0-9]*;)")


def repair_xml(text: str) -> str:
    """Best effort fix of a broken feed: drop characters XML forbids, escape
    bare ampersands and let lxml's recovering parser close mismatched tags."""
    text = CONTROL_CHARS.sub("", text.lstrip("\ufeff"))
    text = BARE_AMP.sub("&amp;", text)
    parser = etree.XMLParser(recover=True, huge_tree=True, resolve_entities=False)
    try:
        root = etree.fromstring(text.encode("utf-8"), parser)
    except (etree.XMLSyntaxError, ValueError):
        return text
    if root is None:
        return text
    return etree.tostring(root, encoding="unicode")


ITEM_BLOCK = re.compile(r"<(item|entry)\b.*?</\1\s*>", re.S | re.I)


def salvage_items(text: str) -> str:
    """Rebuild a feed from its <item>/<entry> blocks alone, each repaired on
    its own, so a broken channel header cannot swallow the items."""
    matches = list(ITEM_BLOCK.finditer(text))
    blocks = "".join(repair_xml(m.group(0)) for m in matches)
    if matches and matches[0].group(1).lower() == "entry":
        return f'<feed xmlns="http://www.w3.org/2005/Atom">{blocks}</feed>'
    return f'<rss version="2.0"><channel><title>-</title>{blocks}</channel></rss>'


CAP_NAMESPACES = (
    "urn:oasis:names:tc:emergency:cap:1.2",
    "urn:oasis:names:tc:emergency:cap:1.1",
    "urn:oasis:names:tc:emergency:cap:1.0",
)


def embedded_alerts(text: str) -> list[etree._Element] | None:
    """CAP <alert> elements written inside the entries of a feed.

    Some feeds (for example Brazil's civil protection) put the whole CAP
    message in each Atom entry instead of linking to it. Returns None when the
    feed has no embedded alerts, so the normal link-following path is used.
    """
    if not any(ns in text for ns in CAP_NAMESPACES):
        return None
    parser = etree.XMLParser(recover=True, huge_tree=True, resolve_entities=False)
    try:
        root = etree.fromstring(CONTROL_CHARS.sub("", text).encode("utf-8"), parser)
    except (etree.XMLSyntaxError, ValueError):
        return None
    if root is None or etree.QName(root).localname == "alert":
        return None
    found = []
    for ns in CAP_NAMESPACES:
        found.extend(root.iter(f"{{{ns}}}alert"))
    return found or None


ATOM = "{http://www.w3.org/2005/Atom}"


def embedded_link(alert: etree._Element, feed_url: str) -> str:
    """Web link of the feed entry holding an embedded alert.

    Uses the entry's own <link> (Atom href or RSS text) when it is a web
    address, and falls back to the feed URL, the best original available.
    """
    entry = alert.getparent()
    while entry is not None and etree.QName(entry).localname not in ("entry", "item"):
        entry = entry.getparent()
    if entry is None:
        return feed_url
    for link in entry.findall(f"{ATOM}link") + entry.findall("link"):
        if link.get("rel", "alternate") not in ("alternate", "related"):
            continue
        href = (link.get("href") or link.text or "").strip()
        if href and not is_web_url(href):
            href = urljoin(feed_url, href)
        if is_web_url(href):
            return href
    return feed_url


def _cap_child(alert: etree._Element, name: str) -> str:
    ns = etree.QName(alert).namespace
    child = alert.find(f"{{{ns}}}{name}")
    return (child.text or "").strip() if child is not None else ""


def decode_xml(raw: bytes) -> str:
    """Decode by the XML declaration (UTF-8 if none) and drop the declaration.

    The declaration is removed so the parsers do not decode the text twice.
    """
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    match = XML_DECL.match(raw)
    encoding = match.group(1).decode() if match else "utf-8"
    try:
        text = raw.decode(encoding, errors="replace")
    except LookupError:
        text = raw.decode("utf-8", errors="replace")
    return re.sub(r"^\s*<\?xml[^>]*\?>", "", text, count=1)


def is_web_url(url: str) -> bool:
    return urlparse(url).scheme in ("http", "https") and bool(urlparse(url).netloc)


@dataclass
class FeedResult:
    source: Source
    url: str
    features: list = field(default_factory=list)
    items: int = 0
    skipped_old: int = 0
    bad_alerts: int = 0
    bad_example: str = ""
    read: int = 0  # CAP messages read (before the 24-hour and duplicate checks)
    replaced: set = field(default_factory=set)
    error: str | None = None


def _entry_time(entry) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        value = entry.get(key)
        if value:
            return datetime(*value[:6], tzinfo=timezone.utc)
    return None


def _entry_link(entry) -> str:
    for link in entry.get("links", []):
        if link.get("type") in ("application/cap+xml", "application/xml", "text/xml"):
            return link.get("href", "")
    return entry.get("link") or entry.get("id") or ""


ROOT_TAG = re.compile(r"<([A-Za-z_][\w.-]*:)?([A-Za-z_][\w.-]*)[\s>/]")


def _root_tag(text: str) -> str:
    """Local name of the first element, skipping declarations and comments."""
    body = re.sub(r"<\?.*?\?>|<!--.*?-->|<!DOCTYPE[^>]*>", "", text[:20000], flags=re.S)
    match = ROOT_TAG.search(body)
    return match.group(2) if match else ""


def _looks_like_cap(text: str) -> bool:
    return _root_tag(text) == "alert"


def process_feed(
    source: Source,
    url: str,
    get: Getter,
    now: datetime,
    country_points: dict,
) -> FeedResult:
    result = FeedResult(source=source, url=url)
    try:
        text = get(url, ACCEPT_FEED, FEED_TIMEOUT)
    except Exception as exc:  # network, HTTP status, TLS ...
        result.error = f"{exc.__class__.__name__}: {exc}"[:300]
        return result

    # Some sources publish a single CAP message instead of a feed, and some
    # put whole CAP messages inside their feed entries. A feed with embedded
    # alerts is read from those alone: entries that only link to a CAP message
    # are not followed. No known feed mixes the two (Brazil SEDEC embeds all).
    embedded = None if _looks_like_cap(text) else embedded_alerts(text)
    if _looks_like_cap(text):
        documents = [(url, text)]
    elif embedded is not None:
        documents = []
        for element in embedded:
            result.items += 1
            sent = parse_time(_cap_child(element, "sent"))
            if sent is not None and sent < now - WINDOW - timedelta(hours=1):
                result.skipped_old += 1
                continue
            if len(documents) < MAX_ITEMS_PER_FEED:
                documents.append(
                    (
                        embedded_link(element, url),
                        etree.tostring(element, encoding="unicode"),
                    )
                )
    else:
        parsed = feedparser.parse(text)
        if parsed.bozo and not parsed.entries:
            parsed = feedparser.parse(repair_xml(text))
        if not parsed.entries and ITEM_BLOCK.search(text):
            parsed = feedparser.parse(salvage_items(text))
        if not parsed.entries and _root_tag(text).lower() == "html":
            # Some servers answer cloud machines with a web page (a block or
            # error page) instead of the feed. That is a failure, not an
            # empty feed.
            title = re.search(r"<title[^>]*>(.*?)</title>", text, re.S | re.I)
            name = " ".join(title.group(1).split())[:120] if title else "no title"
            result.error = f"web page instead of a feed: {name}"
            return result
        if parsed.bozo and not parsed.entries:
            result.error = f"not a feed: {parsed.get('bozo_exception', 'unknown')}"[
                :300
            ]
            return result
        documents = []
        for entry in parsed.entries[:MAX_ITEMS_PER_FEED]:
            result.items += 1
            when = _entry_time(entry)
            if when is not None and when < now - WINDOW - timedelta(hours=1):
                result.skipped_old += 1
                continue
            link = _entry_link(entry)
            if link and not is_web_url(link):
                link = urljoin(url, link)  # relative links are common
            if is_web_url(link):
                documents.append((link, None))
            else:
                result.bad_alerts += 1
                if not result.bad_example:
                    result.bad_example = f"item without a web link: {link!r}"[:300]

    def load(item):
        link, body = item
        try:
            if body is None:
                body = get(link, ACCEPT_CAP, ALERT_TIMEOUT)
            return link, parse_cap(body)
        except Exception as exc:  # network, HTTP status or CAPError
            return link, exc

    with ThreadPoolExecutor(max_workers=8) as pool:
        loaded = list(pool.map(load, documents))
    for link, alerts in loaded:
        if isinstance(alerts, Exception):
            result.bad_alerts += 1
            if not result.bad_example:
                result.bad_example = f"{link}: {alerts.__class__.__name__}: {alerts}"[
                    :300
                ]
            continue
        for alert in alerts:
            if str(alert.get("cap_message_type", "")).strip() in ("Update", "Cancel"):
                result.replaced |= referenced_ids(str(alert.get("cap_references", "")))
            feature = alert_to_feature(alert, source, link, country_points)
            if feature is not None:
                result.read += 1
                result.features.append(feature)
    return result


def is_current(feature: dict, now: datetime) -> bool:
    """Issued in the last 24 hours and not expired."""
    p = feature["properties"]
    sent = parse_time(p.get("sent"))
    if sent is None or sent < now - WINDOW or sent > now + timedelta(hours=1):
        return False
    expires = parse_time(p.get("expires"))
    return expires is None or expires > now


def referenced_ids(references: str) -> set[str]:
    """Identifiers in a CAP <references> value ('sender,identifier,sent ...')."""
    ids = set()
    for ref in references.split():
        # A sender may itself contain commas, so take the identifier from the end.
        parts = ref.split(",")
        if len(parts) >= 3:
            ids.add(parts[-2])
    return ids


def _authority_group(source_id: str) -> str:
    """'bh-meteo-en' and 'bh-meteo-ar' are one authority in two languages."""
    return source_id.rsplit("-", 1)[0] if source_id.count("-") >= 2 else source_id


def _translation_key(feature: dict) -> str:
    """Fields that are the same in every language version of one alert."""
    p = feature["properties"]
    geom = json.dumps(feature["geometry"]["coordinates"])[:4000]
    parts = [
        _authority_group(p["source_id"]),
        p["sent"],
        hashlib.sha1(geom.encode()).hexdigest(),
        p["severity"],
        p["urgency"],
        p["certainty"],
        str(p.get("onset")),
        str(p.get("expires")),
    ]
    return "|".join(parts)


def _is_english(feature: dict) -> bool:
    return feature["properties"]["language"].lower().startswith("en")


def select_features(
    features: list[dict], now: datetime, replaced: set[str] | None = None
) -> list[dict]:
    """Current alerts only, without superseded or duplicate-language copies.

    Copies are merged only across different feeds of the same authority (one
    feed per language). Alerts from one feed are never merged with each other,
    except when the same CAP message was read twice.
    """
    replaced = set(replaced or ())
    for f in features:
        if f["properties"].get("msg_type") in ("Update", "Cancel"):
            replaced |= referenced_ids(f["properties"].get("references", ""))
    seen: set[tuple[str, str]] = set()
    groups: dict[str, dict[str, list[dict]]] = {}
    for f in features:
        p = f["properties"]
        if p["id"] in replaced or not is_current(f, now):
            continue
        if (p["source_id"], p["id"]) in seen:
            continue
        seen.add((p["source_id"], p["id"]))
        groups.setdefault(_translation_key(f), {}).setdefault(
            p["source_id"], []
        ).append(f)
    kept: list[dict] = []
    for by_source in groups.values():
        if len(by_source) == 1:
            kept.extend(next(iter(by_source.values())))
            continue
        # Same alert from several language feeds: keep one feed's copies,
        # English first, then the first feed in source-list order.
        chosen = sorted(by_source.values(), key=lambda fs: (not _is_english(fs[0]),))[0]
        kept.extend(chosen)
    order = {s: i for i, s in enumerate(("Extreme", "Severe", "Moderate", "Minor"))}
    return sorted(
        kept,
        key=lambda f: (
            order.get(f["properties"]["severity"], 9),
            f["properties"]["sent"],
        ),
    )


def area_collection(features: list[dict]) -> list[dict]:
    """One GeoJSON feature per CAP area. Areas without their own shape have no
    geometry: the page draws their regions (region_ids) or the country."""
    out = []
    for f in features:
        p = f["properties"]
        for n, area in enumerate(p.get("areas", [])):
            out.append(
                {
                    "type": "Feature",
                    "id": f"{p['id']}#{n}",
                    "geometry": area.get("_geometry"),
                    "properties": {
                        "alert_id": p["id"],
                        "area_name": area["name"],
                        "match": area["match"],
                        "region_ids": area["region_ids"],
                        "geocodes": area["geocodes"],
                        "severity": p["severity"],
                        "country_code": p["country_code"],
                    },
                }
            )
    return out


def load_source_list(location: str, get: Getter) -> str:
    if location.startswith(("http://", "https://")):
        return get(location, "application/json", FEED_TIMEOUT)
    return Path(location).read_text(encoding="utf-8")


def build(
    out_dir: Path,
    source_location: str = DEFAULT_SOURCE_LIST,
    get: Getter | None = None,
    now: datetime | None = None,
    workers: int = 12,
) -> dict:
    """Run the whole fetch and write both files. Returns the status dict."""
    get = get or http_getter()
    now = now or datetime.now(timezone.utc)
    started = time.monotonic()
    country_points = json.loads(COUNTRY_POINTS.read_text(encoding="utf-8"))
    sources = official_sources(
        parse_source_list(load_source_list(source_location, get))
    )
    jobs = [(s, url) for s in sources for url in s.feed_urls]

    with ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(
            pool.map(lambda j: process_feed(j[0], j[1], get, now, country_points), jobs)
        )

    replaced = set().union(*(r.replaced for r in results)) if results else set()
    features = select_features([f for r in results for f in r.features], now, replaced)
    countries = sorted({f["properties"]["country_code"] for f in features})
    status = {
        "generated": iso(now),
        "window_hours": int(WINDOW.total_seconds() // 3600),
        "source_list": source_location,
        "feeds_total": len(results),
        "feeds_ok": sum(r.error is None for r in results),
        "feeds_failed": sum(r.error is not None for r in results),
        "alerts": len(features),
        "countries": len(countries),
        "alerts_unreadable": sum(r.bad_alerts for r in results),
        "alerts_schema_invalid": sum(
            1 for f in features if not f["properties"].get("schema_valid", True)
        ),
        "duration_seconds": round(time.monotonic() - started, 1),
        "failed": [
            {
                "source_id": r.source.source_id,
                "authority": r.source.authority,
                "country": r.source.country,
                "url": r.url,
                "error": r.error,
            }
            for r in results
            if r.error is not None
        ],
        "sources": [
            {
                "source_id": r.source.source_id,
                "authority": r.source.authority,
                "country": r.source.country,
                "country_code": r.source.country_code,
                "url": r.url,
                "register_url": r.source.register_url,
                "ok": r.error is None,
                "unreadable": r.bad_alerts,
                "unreadable_example": r.bad_example,
                "items": r.items,
                "items_older_than_window": r.skipped_old,
                "alerts_read": r.read,
                "alerts": sum(
                    1
                    for f in features
                    if f["properties"]["source_id"] == r.source.source_id
                ),
            }
            for r in results
        ],
    }
    area_features = area_collection(features)
    placed = [a["properties"]["match"] for a in area_features]
    status["areas"] = {m: placed.count(m) for m in ("outline", "code", "name", "none")}
    for f in features:
        for area in f["properties"]["areas"]:
            area.pop("_geometry", None)
    geojson = {
        "type": "FeatureCollection",
        "generated": status["generated"],
        "features": features,
    }
    pcodes = default_pcodes()
    status["match_share_by_country"] = match_share_by_country(features)
    status["boundary_set_by_country"] = boundary_set_by_country(
        status["match_share_by_country"], pcodes
    )
    status["pcodes"] = {
        "source": pcodes["source"].get("name", ""),
        "url": pcodes["source"].get("url", ""),
        "licence": pcodes["source"].get("licence", ""),
        "data_date": pcodes.get("data_date", ""),
        "regions_with_pcode": len(pcodes["regions"]),
    }
    # Weekly people data (workflow people-data), added to the site before this
    # build; listed here so every source shows in one status file.
    status["people"] = people_status(out_dir / "people")
    status["idmc"] = idmc.status_block(out_dir / "people" / "idmc.json")
    status["glide"] = glide.status_block(out_dir / "people" / "glide.json")
    # GDACS automatic alerts: one feed request per build, own file.
    status["gdacs"] = gdacs.build(out_dir, get, now, pcodes=pcodes)
    # USGS earthquakes M4.5+ of 7 days: one request, own file, linked to GDACS.
    status["usgs"] = usgs.build(out_dir, get, now, pcodes=pcodes)
    # NASA EONET open storms and volcanoes: one request, own file, linked to GDACS.
    status["eonet"] = eonet.build(out_dir, get, now, pcodes=pcodes)
    # Open-Meteo river flood signals (GloFAS): made twice a day by the
    # flood-data workflow and copied into the site before this build.
    status["open_meteo_flood"] = flood.status_block(out_dir)
    pcode_of = pcodes["regions"]
    for a in area_features:
        props = a["properties"]
        props["pcodes"] = [
            pcode_of[r]["pcode"] for r in props.get("region_ids", []) if r in pcode_of
        ]
    regions = {"generated": status["generated"]}
    regions.update(summaries(features, default_index(), pcodes))
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, data in (
        ("alerts.geojson", geojson),
        (
            "areas.geojson",
            {
                "type": "FeatureCollection",
                "generated": status["generated"],
                "features": area_features,
            },
        ),
        ("regions.json", regions),
    ):
        (out_dir / name).write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")),
            encoding="utf-8",
        )
    # Hazards and people per region, from the files written above: run last.
    status["situation"] = situation.build(out_dir, now)
    (out_dir / "status.json").write_text(
        json.dumps(status, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    return status


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default="data", help="output folder (default: data)")
    parser.add_argument(
        "--sources", default=DEFAULT_SOURCE_LIST, help="source list URL or file"
    )
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    status = build(Path(args.out), args.sources, workers=args.workers)
    log.info(
        "%s alerts from %s countries; feeds ok %s, failed %s; %ss",
        status["alerts"],
        status["countries"],
        status["feeds_ok"],
        status["feeds_failed"],
        status["duration_seconds"],
    )
    # Exit 0 even when feeds fail: failures are data, listed in status.json.
    # Only a missing source list is fatal (handled by the exception above).
    return 0


if __name__ == "__main__":
    sys.exit(main())
