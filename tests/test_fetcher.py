"""AGPT-30: the CAP alert fetcher. No network: every HTTP call is faked."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from cap_alerts import cap, fetch, sources

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
POLYGON = "26.5,50.3 26.0,50.3 26.0,50.8 26.5,50.8 26.5,50.3"


def ts(hours_ago: float) -> str:
    return (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def cap_xml(
    ident="urn:test:1",
    sent_hours_ago=1.0,
    expires_in_hours=6.0,
    status="Actual",
    msg_type="Alert",
    references=None,
    severity="Severe",
    polygon=POLYGON,
    circle=None,
    languages=("en",),
    event="Heavy rain",
):
    refs = f"<references>{references}</references>" if references else ""
    expires = (NOW + timedelta(hours=expires_in_hours)).strftime(
        "%Y-%m-%dT%H:%M:%S+00:00"
    )
    area = "<areaDesc>Test area</areaDesc>"
    if polygon:
        area += f"<polygon>{polygon}</polygon>"
    if circle:
        area += f"<circle>{circle}</circle>"
    infos = "".join(f"""<info><language>{lang}</language><category>Met</category>
        <event>{event} {lang}</event><urgency>Expected</urgency>
        <severity>{severity}</severity><certainty>Likely</certainty>
        <expires>{expires}</expires><senderName>Jane Example</senderName>
        <headline>{event} warning {lang}</headline>
        <description>Rain.</description><contact>jane@example.org</contact>
        <area>{area}</area></info>""" for lang in languages)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
<identifier>{ident}</identifier><sender>jane@example.org</sender>
<sent>{ts(sent_hours_ago)}</sent><status>{status}</status>
<msgType>{msg_type}</msgType><scope>Public</scope>{refs}{infos}</alert>"""


def rss(items):
    body = "".join(
        f"<item><title>{t}</title><link>{link}</link><pubDate>{d}</pubDate></item>"
        for t, link, d in items
    )
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{body}</channel></rss>'


def rfc822(hours_ago):
    return (NOW - timedelta(hours=hours_ago)).strftime("%a, %d %b %Y %H:%M:%S +0000")


SOURCE_LIST = {
    "sources": [
        {
            "source": {
                "sourceId": "bh-meteo-en",
                "byLanguage": [
                    {"code": "en", "name": "Bahrain: Meteorological Directorate"}
                ],
                "authorName": "Jane Example",
                "authorEmail": "jane@example.org",
                "sourceIsOfficial": True,
                "capAlertFeed": "https://feeds.test/bh.xml",
                "capAlertFeedStatus": "operating",
                "registerUrl": "https://alertingauthority.wmo.int/authorities.php?recId=1",
                "authorityCountry": "bh",
            }
        },
        {
            "source": {
                "sourceId": "zz-down-en",
                "byLanguage": [{"code": "en", "name": "Nowhere: Broken Service"}],
                "sourceIsOfficial": True,
                "capAlertFeed": "https://feeds.test/down.xml",
                "capAlertFeedStatus": "operating",
                "authorityCountry": "zz",
            }
        },
        {
            "source": {
                "sourceId": "xx-unofficial-en",
                "byLanguage": [{"code": "en", "name": "Elsewhere: Hobby Feed"}],
                "sourceIsOfficial": False,
                "capAlertFeed": "https://feeds.test/unofficial.xml",
                "authorityCountry": "xx",
            }
        },
    ]
}
POINTS = {"BH": {"name": "Bahrain", "lon": 50.5, "lat": 26.0}}


class FakeWeb:
    def __init__(self, pages):
        self.pages = pages
        self.calls = []

    def __call__(self, url, accept, timeout):
        self.calls.append(url)
        page = self.pages.get(url)
        if page is None or isinstance(page, Exception):
            raise page or ConnectionError(f"no route to {url}")
        return page


def bh_source():
    return sources.parse_source_list(json.dumps(SOURCE_LIST))[0]


# Source list ----------------------------------------------------------------
def test_source_list_keeps_only_needed_fields_and_no_contacts():
    parsed = sources.parse_source_list(json.dumps(SOURCE_LIST))
    assert [s.source_id for s in parsed] == [
        "bh-meteo-en",
        "zz-down-en",
        "xx-unofficial-en",
    ]
    bh = parsed[0]
    assert bh.country == "Bahrain"
    assert bh.authority == "Meteorological Directorate"
    assert bh.country_code == "BH"
    assert "jane" not in repr(bh).lower()


def test_only_official_operating_sources_are_used():
    parsed = sources.parse_source_list(json.dumps(SOURCE_LIST))
    assert [s.source_id for s in sources.official_sources(parsed)] == [
        "bh-meteo-en",
        "zz-down-en",
    ]


def test_source_with_several_feeds_is_split():
    data = {"sources": [{"source": {"sourceId": "a", "capAlertFeed": "u1, u2"}}]}
    assert sources.parse_source_list(json.dumps(data))[0].feed_urls == ("u1", "u2")


# CAP to feature -------------------------------------------------------------
def feature(xml, link="https://feeds.test/a.xml"):
    alert = cap.parse_cap(xml)[0]
    return cap.alert_to_feature(alert, bh_source(), link, POINTS)


def test_feature_has_every_required_field():
    f = feature(cap_xml())
    p = f["properties"]
    for key in (
        "headline",
        "event",
        "severity",
        "urgency",
        "certainty",
        "sent",
        "expires",
        "authority",
        "country",
        "link",
    ):
        assert p[key], key
    assert p["sent"] == "2026-12-19T11:00:00Z"
    assert p["expires"] == "2026-12-19T18:00:00Z"
    assert p["authority"] == "Meteorological Directorate"
    assert p["country"] == "Bahrain"
    assert p["link"] == "https://feeds.test/a.xml"


def test_polygon_becomes_lon_lat_multipolygon():
    f = feature(cap_xml())
    assert f["geometry"]["type"] == "MultiPolygon"
    ring = f["geometry"]["coordinates"][0][0]
    assert ring[0] == [50.3, 26.5]
    assert ring[0] == ring[-1]
    assert f["properties"]["area_shape"] is True


def test_circle_becomes_closed_polygon():
    f = feature(cap_xml(polygon=None, circle="26.2,50.5 10"))
    ring = f["geometry"]["coordinates"][0][0]
    assert len(ring) == cap.CIRCLE_POINTS + 1
    assert ring[0] == ring[-1]
    lats = [p[1] for p in ring]
    assert max(lats) == pytest.approx(26.2 + 10 / 111.32, abs=0.01)


def test_alert_without_shape_is_a_country_point():
    f = feature(cap_xml(polygon=None))
    assert f["geometry"] == {"type": "Point", "coordinates": [50.5, 26.0]}
    assert f["properties"]["area_shape"] is False


@pytest.mark.parametrize("bad", ["91,0 0,0 0,1", "a,b c,d e,f", "1,1"])
def test_invalid_polygon_is_ignored(bad):
    assert cap.polygon_to_ring(bad) is None


@pytest.mark.parametrize("status", ["Test", "Exercise", "System", "Draft"])
def test_non_actual_alerts_are_dropped(status):
    assert feature(cap_xml(status=status)) is None


def test_cancel_messages_are_dropped():
    assert feature(cap_xml(msg_type="Cancel")) is None


def test_english_info_block_is_preferred():
    f = feature(cap_xml(languages=("ar", "en")))
    assert f["properties"]["language"] == "en"
    assert f["properties"]["event"] == "Heavy rain en"


def test_no_personal_contact_data_in_feature():
    text = json.dumps(feature(cap_xml()))
    assert "jane" not in text.lower()


def test_unknown_severity_is_kept():
    assert feature(cap_xml(severity="Unknown"))["properties"]["severity"] == "Unknown"


def test_schema_invalid_alert_is_still_read():
    f = feature(cap_xml(severity="Bad"))
    assert f["properties"]["severity"] == "Unknown"
    assert f["properties"]["schema_valid"] is False


def test_garbage_is_a_cap_error():
    with pytest.raises(cap.CAPError):
        cap.parse_cap("<html>not cap</html>")


# Whole run ------------------------------------------------------------------
def run(tmp_path, pages):
    (tmp_path / "sources.json").write_text(json.dumps(SOURCE_LIST))
    web = FakeWeb(pages)
    status = fetch.build(
        tmp_path / "data", str(tmp_path / "sources.json"), get=web, now=NOW
    )
    geo = json.loads((tmp_path / "data" / "alerts.geojson").read_text())
    return status, geo, web


def test_build_writes_geojson_and_status_and_survives_failed_feed(tmp_path):
    pages = {
        "https://feeds.test/bh.xml": rss(
            [
                ("new", "https://feeds.test/1.xml", rfc822(1)),
                ("old", "https://feeds.test/old.xml", rfc822(40)),
            ]
        ),
        "https://feeds.test/1.xml": cap_xml(),
        "https://feeds.test/down.xml": TimeoutError("timed out"),
    }
    status, geo, web = run(tmp_path, pages)
    assert geo["type"] == "FeatureCollection"
    assert len(geo["features"]) == 1
    assert status["feeds_total"] == 2
    assert status["feeds_ok"] == 1
    assert status["feeds_failed"] == 1
    failed = status["failed"][0]
    assert failed["source_id"] == "zz-down-en"
    assert "timed out" in failed["error"]
    # Old feed items are skipped without downloading them.
    assert "https://feeds.test/old.xml" not in web.calls
    # The unofficial source is never fetched.
    assert "https://feeds.test/unofficial.xml" not in web.calls
    assert status["alerts"] == 1 and status["countries"] == 1
    saved = json.loads((tmp_path / "data" / "status.json").read_text())
    assert saved["failed"][0]["url"] == "https://feeds.test/down.xml"


def test_only_last_24_hours_and_unexpired(tmp_path):
    items = [
        ("fresh", "https://feeds.test/fresh.xml", rfc822(2)),
        ("too old", "https://feeds.test/aged.xml", rfc822(2)),
        ("expired", "https://feeds.test/expired.xml", rfc822(2)),
    ]
    pages = {
        "https://feeds.test/bh.xml": rss(items),
        "https://feeds.test/fresh.xml": cap_xml(ident="fresh", sent_hours_ago=23),
        "https://feeds.test/aged.xml": cap_xml(ident="aged", sent_hours_ago=25),
        "https://feeds.test/expired.xml": cap_xml(ident="exp", expires_in_hours=-1),
    }
    _, geo, _ = run(tmp_path, pages)
    assert [f["properties"]["id"] for f in geo["features"]] == ["fresh"]


def two_language_sources():
    data = json.loads(json.dumps(SOURCE_LIST))
    ar = json.loads(json.dumps(data["sources"][0]))
    ar["source"]["sourceId"] = "bh-meteo-ar"
    ar["source"]["capAlertFeed"] = "https://feeds.test/bh-ar.xml"
    data["sources"].insert(0, ar)
    return data


def test_same_alert_in_two_language_feeds_is_shown_once_in_english(tmp_path):
    (tmp_path / "sources.json").write_text(json.dumps(two_language_sources()))
    pages = {
        "https://feeds.test/bh-ar.xml": rss(
            [("a", "https://feeds.test/ar.xml", rfc822(1))]
        ),
        "https://feeds.test/bh.xml": rss(
            [("e", "https://feeds.test/en.xml", rfc822(1))]
        ),
        "https://feeds.test/ar.xml": cap_xml(ident="ar-1", languages=("ar",)),
        "https://feeds.test/en.xml": cap_xml(ident="en-1", languages=("en",)),
        "https://feeds.test/down.xml": rss([]),
    }
    fetch.build(
        tmp_path / "d", str(tmp_path / "sources.json"), get=FakeWeb(pages), now=NOW
    )
    geo = json.loads((tmp_path / "d" / "alerts.geojson").read_text())
    assert [f["properties"]["id"] for f in geo["features"]] == ["en-1"]


def test_different_alerts_from_one_feed_with_same_time_and_no_shape_are_kept(tmp_path):
    items = [
        ("a", "https://feeds.test/a.xml", rfc822(1)),
        ("b", "https://feeds.test/b.xml", rfc822(1)),
    ]
    pages = {
        "https://feeds.test/bh.xml": rss(items),
        "https://feeds.test/a.xml": cap_xml(ident="a", polygon=None, event="Wind"),
        "https://feeds.test/b.xml": cap_xml(ident="b", polygon=None, event="Snow"),
        "https://feeds.test/down.xml": rss([]),
    }
    _, geo, _ = run(tmp_path, pages)
    assert sorted(f["properties"]["id"] for f in geo["features"]) == ["a", "b"]


def test_same_message_listed_twice_is_shown_once(tmp_path):
    items = [
        ("a", "https://feeds.test/a.xml", rfc822(1)),
        ("a again", "https://feeds.test/a2.xml", rfc822(1)),
    ]
    pages = {
        "https://feeds.test/bh.xml": rss(items),
        "https://feeds.test/a.xml": cap_xml(ident="a"),
        "https://feeds.test/a2.xml": cap_xml(ident="a"),
        "https://feeds.test/down.xml": rss([]),
    }
    _, geo, _ = run(tmp_path, pages)
    assert len(geo["features"]) == 1


def test_superseded_alerts_are_dropped(tmp_path):
    items = [
        ("a", "https://feeds.test/a.xml", rfc822(3)),
        ("b", "https://feeds.test/b.xml", rfc822(1)),
        ("c", "https://feeds.test/c.xml", rfc822(1)),
    ]
    pages = {
        "https://feeds.test/bh.xml": rss(items),
        "https://feeds.test/a.xml": cap_xml(ident="first", sent_hours_ago=3),
        "https://feeds.test/b.xml": cap_xml(
            ident="update",
            msg_type="Update",
            references=f"x@example.org,first,{ts(3)}",
            languages=("ar",),
        ),
        "https://feeds.test/c.xml": cap_xml(ident="update-en", msg_type="Update"),
    }
    _, geo, _ = run(tmp_path, pages)
    ids = sorted(f["properties"]["id"] for f in geo["features"])
    # "first" is replaced; both updates are separate messages of one feed.
    assert ids == ["update", "update-en"]


def test_unreadable_alert_is_counted_not_fatal(tmp_path):
    pages = {
        "https://feeds.test/bh.xml": rss(
            [("x", "https://feeds.test/x.xml", rfc822(1))]
        ),
        "https://feeds.test/x.xml": "<html>moved</html>",
        "https://feeds.test/down.xml": rss([]),
    }
    status, geo, _ = run(tmp_path, pages)
    assert geo["features"] == []
    assert status["alerts_unreadable"] == 1
    assert status["feeds_failed"] == 0


def test_feed_that_is_a_single_cap_message(tmp_path):
    pages = {
        "https://feeds.test/bh.xml": cap_xml(ident="direct"),
        "https://feeds.test/down.xml": rss([]),
    }
    _, geo, _ = run(tmp_path, pages)
    assert geo["features"][0]["properties"]["link"] == "https://feeds.test/bh.xml"


def test_features_sorted_most_severe_first(tmp_path):
    items = [
        ("m", "https://feeds.test/m.xml", rfc822(1)),
        ("e", "https://feeds.test/e.xml", rfc822(1)),
    ]
    pages = {
        "https://feeds.test/bh.xml": rss(items),
        "https://feeds.test/m.xml": cap_xml(ident="m", severity="Minor"),
        "https://feeds.test/e.xml": cap_xml(
            ident="e", severity="Extreme", polygon="26,50 27,50 27,51 26,50"
        ),
    }
    _, geo, _ = run(tmp_path, pages)
    assert [f["properties"]["severity"] for f in geo["features"]] == [
        "Extreme",
        "Minor",
    ]


def test_country_points_cover_iso_codes():
    points = json.loads(fetch.COUNTRY_POINTS.read_text())
    for code in ("US", "DE", "BH", "MG", "TC", "CN"):
        assert code in points
        assert -180 <= points[code]["lon"] <= 180


def test_decode_xml_follows_the_declaration():
    raw = '<?xml version="1.0" encoding="ISO-8859-1"?><a>Météo</a>'.encode("latin-1")
    assert fetch.decode_xml(raw) == "<a>Météo</a>"
    assert fetch.decode_xml("<a>Météo</a>".encode()) == "<a>Météo</a>"
    assert fetch.decode_xml(b"\xef\xbb\xbf<?xml version='1.0'?><a/>") == "<a/>"


def test_feed_links_that_are_not_web_urls_are_not_fetched(tmp_path):
    pages = {
        "https://feeds.test/bh.xml": rss(
            [
                ("file", "file:///etc/passwd", rfc822(1)),
                ("ok", "https://feeds.test/1.xml", rfc822(1)),
            ]
        ),
        "https://feeds.test/1.xml": cap_xml(),
        "https://feeds.test/down.xml": rss([]),
    }
    status, geo, web = run(tmp_path, pages)
    assert not any(c.startswith("file:") for c in web.calls)
    assert len(geo["features"]) == 1
    assert status["alerts_unreadable"] == 1


def test_cancel_message_removes_the_alert_it_cancels(tmp_path):
    items = [
        ("a", "https://feeds.test/a.xml", rfc822(3)),
        ("c", "https://feeds.test/c.xml", rfc822(1)),
    ]
    pages = {
        "https://feeds.test/bh.xml": rss(items),
        "https://feeds.test/a.xml": cap_xml(ident="first", sent_hours_ago=3),
        "https://feeds.test/c.xml": cap_xml(
            ident="cancel",
            msg_type="Cancel",
            references=f"Some_Office,_City,first,{ts(3)}",
        ),
        "https://feeds.test/down.xml": rss([]),
    }
    _, geo, _ = run(tmp_path, pages)
    assert geo["features"] == []


def test_schema_invalid_but_readable_alert_is_kept_and_marked():
    xml = cap_xml(references="Office_With,_Comma,x,not-a-date")
    f = feature(xml)
    assert f is not None
    assert f["properties"]["schema_valid"] is False
    assert feature(cap_xml())["properties"]["schema_valid"] is True


def test_referenced_ids_take_identifier_from_the_end():
    refs = "a@b.org,id1,2026-12-19T00:00:00+00:00 Office,_City,id2,2026-12-19T00:00:00+00:00"
    assert fetch.referenced_ids(refs) == {"id1", "id2"}


def test_relative_item_links_are_resolved_against_the_feed(tmp_path):
    pages = {
        "https://feeds.test/bh.xml": rss([("r", "alerts/1.xml", rfc822(1))]),
        "https://feeds.test/alerts/1.xml": cap_xml(),
        "https://feeds.test/down.xml": rss([]),
    }
    _, geo, _ = run(tmp_path, pages)
    assert geo["features"][0]["properties"]["link"] == "https://feeds.test/alerts/1.xml"


def test_atom_feed_with_stylesheet_is_not_mistaken_for_an_alert():
    atom = (
        '<?xml version="1.0"?><?xml-stylesheet href="x.xsl"?><!-- a long comment -->'
        '<feed xmlns="http://www.w3.org/2005/Atom" xmlns:cap="urn:oasis:names:tc:'
        'emergency:cap:1.2"><entry><cap:alert/></entry></feed>'
    )
    assert fetch._looks_like_cap(atom) is False
    assert fetch._looks_like_cap(cap_xml()) is True
