"""AGPT-44: failing feeds and unreadable alerts. No network: HTTP is faked."""

from pathlib import Path

import feedparser
import pytest
import requests
from test_fetcher import cap_xml, rfc822, rss, run

from cap_alerts import eonet, fetch, gdacs, usgs

SAMPLES = Path(__file__).parent / "samples" / "feeds"


# Retries ---------------------------------------------------------------------
class Flaky:
    def __init__(self, failures, exc):
        self.failures = failures
        self.exc = exc
        self.calls = 0

    def __call__(self, url, accept, timeout):
        self.calls += 1
        if self.calls <= self.failures:
            raise self.exc
        return "ok"


def http_error(status):
    resp = requests.Response()
    resp.status_code = status
    return requests.HTTPError(f"{status} error", response=resp)


def test_transient_errors_are_retried_twice_with_growing_backoff():
    pauses = []
    flaky = Flaky(2, requests.ConnectionError("reset"))
    get = fetch.retrying(flaky, retries=2, backoff=2.0, sleep=pauses.append)
    assert get("https://feeds.test/a", "*/*", 5) == "ok"
    assert flaky.calls == 3
    assert pauses == [2.0, 4.0]


def test_gives_up_after_the_retries():
    flaky = Flaky(5, requests.Timeout("slow"))
    get = fetch.retrying(flaky, retries=2, backoff=0, sleep=lambda s: None)
    with pytest.raises(requests.Timeout):
        get("https://feeds.test/a", "*/*", 5)
    assert flaky.calls == 3


@pytest.mark.parametrize("status", [500, 502, 503, 429])
def test_server_errors_are_retried(status):
    flaky = Flaky(1, http_error(status))
    get = fetch.retrying(flaky, retries=2, backoff=0, sleep=lambda s: None)
    assert get("https://feeds.test/a", "*/*", 5) == "ok"


@pytest.mark.parametrize(
    "exc", [http_error(404), requests.exceptions.SSLError("bad cert")]
)
def test_permanent_errors_are_not_retried(exc):
    flaky = Flaky(1, exc)
    get = fetch.retrying(flaky, retries=2, backoff=0, sleep=lambda s: None)
    with pytest.raises(type(exc)):
        get("https://feeds.test/a", "*/*", 5)
    assert flaky.calls == 1


def test_longer_timeouts_and_retries_are_configured():
    assert fetch.FEED_TIMEOUT >= 45
    assert fetch.ALERT_TIMEOUT >= 30
    assert fetch.RETRIES >= 2


# Tolerant XML ------------------------------------------------------------------
def test_byte_order_mark_and_declared_encoding():
    raw = b'\xef\xbb\xbf<?xml version="1.0" encoding="windows-1252"?><a>caf\xe9</a>'
    assert fetch.decode_xml(raw) == "<a>café</a>"


def test_broken_feed_is_repaired(tmp_path):
    pages = {
        "https://feeds.test/bh.xml": (SAMPLES / "broken_rss.xml").read_text(),
        "https://feeds.test/in1.xml": cap_xml(ident="fog"),
        "https://feeds.test/down.xml": rss([]),
    }
    status, geo, _ = run(tmp_path, pages)
    assert status["feeds_failed"] == 0
    assert [f["properties"]["id"] for f in geo["features"]] == ["fog"]


def test_repair_drops_control_characters_and_escapes_ampersands():
    fixed = fetch.repair_xml("<a>x\x01 & y</a>")
    assert fixed == "<a>x &amp; y</a>"


def test_cap_1_1_namespace_is_read(tmp_path):
    old_ns = cap_xml(ident="v11").replace(
        "urn:oasis:names:tc:emergency:cap:1.2", "urn:oasis:names:tc:emergency:cap:1.1"
    )
    pages = {
        "https://feeds.test/bh.xml": rss(
            [("a", "https://feeds.test/v11.xml", rfc822(1))]
        ),
        "https://feeds.test/v11.xml": old_ns,
        "https://feeds.test/down.xml": rss([]),
    }
    _, geo, _ = run(tmp_path, pages)
    assert [f["properties"]["id"] for f in geo["features"]] == ["v11"]


# CAP messages inside feed entries (Brazil SEDEC) -------------------------------
def test_alerts_embedded_in_atom_entries_are_read_without_fetching(tmp_path):
    pages = {
        "https://feeds.test/bh.xml": (SAMPLES / "embedded_cap_atom.xml").read_text(),
        "https://feeds.test/down.xml": rss([]),
    }
    status, geo, web = run(tmp_path, pages)
    assert [f["properties"]["id"] for f in geo["features"]] == ["204998/2026"]
    feature = geo["features"][0]["properties"]
    assert feature["link"] == "https://feeds.test/bh.xml"
    assert status["alerts_unreadable"] == 0
    # The entry ids ("204998/2026") are never fetched as if they were links.
    # (The GDACS, USGS and EONET requests and the Open-Meteo flood requests
    # per build are separate sources.)
    feed_calls = [
        u
        for u in web.calls
        if u not in (gdacs.FEED_URL, usgs.FEED_URL, eonet.FEED_URL)
        and not u.startswith("https://flood-api.open-meteo.com/")
    ]
    assert sorted(feed_calls) == [
        "https://feeds.test/bh.xml",
        "https://feeds.test/down.xml",
    ]


def test_feed_without_embedded_alerts_uses_links():
    assert fetch.embedded_alerts(rss([("a", "https://x.test/a", rfc822(1))])) is None


def test_broken_atom_feed_keeps_its_entry_links():
    broken = (
        '<feed xmlns="http://www.w3.org/2005/Atom"><title>x <b></title>'
        '<entry><id>1</id><link href="https://feeds.test/e1.xml"/>'
        "<updated>2026-12-19T11:00:00Z</updated></entry></feed>"
    )
    entries = feedparser.parse(fetch.salvage_items(broken)).entries
    assert [e.link for e in entries] == ["https://feeds.test/e1.xml"]


@pytest.mark.parametrize(
    "exc",
    [
        requests.exceptions.InvalidURL("bad url"),
        requests.exceptions.MissingSchema("no scheme"),
        requests.exceptions.TooManyRedirects("loop"),
    ],
)
def test_malformed_requests_are_not_retried(exc):
    flaky = Flaky(1, exc)
    get = fetch.retrying(flaky, retries=2, backoff=0, sleep=lambda s: None)
    with pytest.raises(type(exc)):
        get("https://feeds.test/a", "*/*", 5)
    assert flaky.calls == 1


class FakeResponse:
    def __init__(self, body: bytes, declared: str = ""):
        self.body = body
        self.headers = {"Content-Length": declared} if declared else {}

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self.body), chunk_size):
            yield self.body[i : i + chunk_size]


def test_download_within_the_cap_is_read():
    assert fetch.read_capped(FakeResponse(b"<a/>"), limit=10) == b"<a/>"


@pytest.mark.parametrize(
    "resp", [FakeResponse(b"x" * 5, declared="500"), FakeResponse(b"x" * 50)]
)
def test_download_over_the_cap_is_refused(resp):
    with pytest.raises(fetch.TooLarge):
        fetch.read_capped(resp, limit=10)


def test_oversized_download_is_not_retried():
    flaky = Flaky(1, fetch.TooLarge("too big"))
    get = fetch.retrying(flaky, retries=2, backoff=0, sleep=lambda s: None)
    with pytest.raises(fetch.TooLarge):
        get("https://feeds.test/a", "*/*", 5)
    assert flaky.calls == 1


def test_embedded_alert_uses_its_entry_link_when_there_is_one(tmp_path):
    feed = (SAMPLES / "embedded_cap_atom.xml").read_text()
    feed = feed.replace(
        "<id>204998/2026</id>\n    <updated>",
        '<id>204998/2026</id>\n    <link href="https://feeds.test/alert/204998"/>'
        "\n    <updated>",
        1,
    )
    pages = {"https://feeds.test/bh.xml": feed, "https://feeds.test/down.xml": rss([])}
    _, geo, web = run(tmp_path, pages)
    link = geo["features"][0]["properties"]["link"]
    assert link == "https://feeds.test/alert/204998"
    assert link not in web.calls


def test_status_shows_items_and_alerts_read_per_feed(tmp_path):
    pages = {
        "https://feeds.test/bh.xml": rss(
            [
                ("new", "https://feeds.test/1.xml", rfc822(1)),
                ("old", "https://feeds.test/old.xml", rfc822(40)),
            ]
        ),
        "https://feeds.test/1.xml": cap_xml(),
        "https://feeds.test/down.xml": rss([]),
    }
    status, _, _ = run(tmp_path, pages)
    bh = next(s for s in status["sources"] if s["source_id"] == "bh-meteo-en")
    assert bh["items"] == 2
    assert bh["items_older_than_window"] == 1
    assert bh["alerts_read"] == 1


def test_web_page_instead_of_feed_is_a_failure_not_an_empty_feed(tmp_path):
    page = (
        "<!DOCTYPE html><html><head><title>Access denied</title></head><body/></html>"
    )
    pages = {"https://feeds.test/bh.xml": page, "https://feeds.test/down.xml": rss([])}
    status, _, _ = run(tmp_path, pages)
    failed = {f["source_id"]: f["error"] for f in status["failed"]}
    assert failed["bh-meteo-en"] == "web page instead of a feed: Access denied"


def test_empty_feed_is_still_ok(tmp_path):
    pages = {
        "https://feeds.test/bh.xml": rss([]),
        "https://feeds.test/down.xml": rss([]),
    }
    status, _, _ = run(tmp_path, pages)
    assert status["feeds_failed"] == 0
