"""AGPT-42: CAP areas placed on regions, area features and region summaries.

No network: the region index is the committed Natural Earth file or a small
hand-made one, and every HTTP call is faked."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from cap_alerts import cap, fetch, regions, sources

NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)
SHAPE = "50.0,30.0 50.0,30.5 50.5,30.5 50.0,30.0"

SMALL = regions.RegionIndex(
    [
        {
            "id": "UA-32",
            "cc": "UA",
            "name": "Kyiv",
            "type": "Region",
            "names": ["Kiev Oblast"],
            "codes": ["UA-32", "UA.KV"],
        },
        {
            "id": "UA-30",
            "cc": "UA",
            "name": "Kyiv",
            "type": "City",
            "names": ["Kiev City"],
            "codes": ["UA-30", "UA.KC"],
        },
        {
            "id": "UA-46",
            "cc": "UA",
            "name": "L'viv",
            "type": "Region",
            "names": ["Lviv"],
            "codes": ["UA-46"],
        },
        {
            "id": "DE-SN",
            "cc": "DE",
            "name": "Sachsen",
            "type": "Land",
            "names": ["Saxony"],
            "codes": ["DE-SN"],
        },
        {
            "id": "DE-BY",
            "cc": "DE",
            "name": "Bayern",
            "type": "Land",
            "names": ["Bavaria"],
            "codes": ["DE-BY"],
        },
    ]
)


# Name normalisation --------------------------------------------------------
def test_normalize_drops_case_accents_punctuation_and_generic_words():
    assert regions.normalize("Județul Cluj") == "cluj"
    assert regions.normalize("KYIV OBLAST") == "kyiv"
    assert regions.normalize("L'viv") == "l viv"
    assert regions.normalize("") == ""


# Matching ------------------------------------------------------------------
def test_code_is_matched_in_every_spelling():
    assert SMALL.by_code("UA", "UA-32") == "UA-32"
    assert SMALL.by_code("UA", "32") == "UA-32"
    assert SMALL.by_code("UA", "kv") == "UA-32"
    assert SMALL.by_code("UA", "99") is None
    # A code is only looked up in the alert's own country.
    assert SMALL.by_code("DE", "UA-32") is None


def test_code_wins_over_name():
    area = {"name": "Saxony", "geocodes": [{"name": "ISO", "value": "DE-BY"}]}
    assert SMALL.place("DE", area) == {"match": "code", "region_ids": ["DE-BY"]}


def test_name_match_when_no_code_matches():
    area = {"name": "Saxony", "geocodes": [{"name": "WARNCELL", "value": "814"}]}
    assert SMALL.place("DE", area) == {"match": "name", "region_ids": ["DE-SN"]}


def test_region_and_city_with_the_same_name_are_told_apart():
    assert SMALL.by_name("UA", "Kyiv Oblast") == ["UA-32"]
    assert SMALL.by_name("UA", "Kyiv city") == ["UA-30"]
    # "Kyiv" alone could be either: not placed rather than guessed.
    assert SMALL.by_name("UA", "Kyiv") == []


def test_list_of_names_places_every_part_or_nothing():
    assert SMALL.by_name("DE", "Saxony and Bavaria") == ["DE-BY", "DE-SN"]
    assert SMALL.by_name("DE", "Sachsen, Bayern") == ["DE-BY", "DE-SN"]
    assert SMALL.by_name("DE", "Saxony and Atlantis") == []


def test_outline_wins_and_unknown_area_is_none():
    shaped = {"name": "Lviv", "geocodes": [], "has_shape": True}
    assert SMALL.place("UA", shaped) == {"match": "outline", "region_ids": []}
    unknown = {"name": "Mountain passes", "geocodes": []}
    assert SMALL.place("UA", unknown) == {"match": "none", "region_ids": []}


def test_committed_index_places_real_names():
    index = regions.default_index()
    assert len(index.info) > 4000
    assert index.by_name("UA", "Kyiv Oblast") == ["UA-32"]
    assert index.by_name("DE", "Sachsen") == ["DE-SN"]
    assert index.by_name("US", "Texas") == ["US-TX"]
    assert index.by_name("RO", "Judetul Cluj") == ["RO-CJ"]
    assert index.by_code("US", "US-TX") == "US-TX"


def test_index_has_no_personal_data_and_only_needed_fields():
    data = json.loads(regions.INDEX.read_text())
    assert "Natural Earth" in data["source"]
    keys = set().union(*(r.keys() for r in data["regions"]))
    assert keys <= {"id", "cc", "name", "type", "names", "codes"}


# Summaries -----------------------------------------------------------------
def _f(sev, cc, placement, region_ids):
    return {
        "properties": {
            "severity": sev,
            "country_code": cc,
            "placement": placement,
            "areas": [{"region_ids": region_ids}],
        }
    }


def test_summaries_keep_highest_severity_and_count_per_region_and_country():
    out = regions.summaries(
        [
            _f("Moderate", "DE", "region", ["DE-SN"]),
            _f("Extreme", "DE", "region", ["DE-SN", "DE-BY"]),
            _f("Severe", "DE", "none", []),
            _f("Rare", "UA", "region", ["UA-46"]),
        ],
        SMALL,
    )
    sn = out["regions"]["DE-SN"]
    assert sn == {
        "severity": "Extreme",
        "alerts": 2,
        "name": "Sachsen",
        "country_code": "DE",
    }
    assert out["regions"]["DE-BY"]["alerts"] == 1
    assert out["regions"]["UA-46"]["severity"] == "Unknown"
    de = out["countries"]["DE"]
    assert de == {
        "severity": "Extreme",
        "alerts": 3,
        "unplaced": 1,
        "unplaced_severity": "Severe",
    }


# CAP areas to features -----------------------------------------------------
def ts(hours_ago):
    return (NOW - timedelta(hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%S+00:00")


def area_xml(name, codes=(), polygon=None):
    geo = "".join(
        f"<geocode><valueName>ISO3166-2</valueName><value>{c}</value></geocode>"
        for c in codes
    )
    poly = f"<polygon>{polygon}</polygon>" if polygon else ""
    return f"<area><areaDesc>{name}</areaDesc>{poly}{geo}</area>"


def cap_xml(ident, areas, severity="Severe"):
    expires = (NOW + timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">
<identifier>{ident}</identifier><sender>met@example.org</sender>
<sent>{ts(1)}</sent><status>Actual</status><msgType>Alert</msgType>
<scope>Public</scope><info><language>en</language><category>Met</category>
<event>Wind</event><urgency>Expected</urgency><severity>{severity}</severity>
<certainty>Likely</certainty><expires>{expires}</expires>
<senderName>Hydromet Centre</senderName><headline>Wind warning</headline>
<description>Wind.</description>{"".join(areas)}</info></alert>"""


SOURCE_LIST = {
    "sources": [
        {
            "source": {
                "sourceId": "ua-met-en",
                "byLanguage": [{"code": "en", "name": "Ukraine: Hydromet Centre"}],
                "sourceIsOfficial": True,
                "capAlertFeed": "https://feeds.test/ua.xml",
                "capAlertFeedStatus": "operating",
                "authorityCountry": "ua",
            }
        }
    ]
}
POINTS = {"UA": {"name": "Ukraine", "lon": 31.0, "lat": 49.0}}


def ua_feature(xml):
    source = sources.parse_source_list(json.dumps(SOURCE_LIST))[0]
    return cap.alert_to_feature(cap.parse_cap(xml)[0], source, "https://x", POINTS)


def test_feature_keeps_every_area_with_geocodes_and_match():
    f = ua_feature(
        cap_xml(
            "a1",
            [area_xml("Kyiv Oblast", ["UA-32"]), area_xml("Lviv Oblast")],
        )
    )
    areas = f["properties"]["areas"]
    assert [a["name"] for a in areas] == ["Kyiv Oblast", "Lviv Oblast"]
    assert areas[0]["geocodes"] == [{"name": "ISO3166-2", "value": "UA-32"}]
    assert [a["match"] for a in areas] == ["code", "name"]
    assert areas[1]["region_ids"] == ["UA-46"]
    assert f["properties"]["placement"] == "region"


@pytest.mark.parametrize(
    "areas, placement",
    [
        ([area_xml("Valley", polygon=SHAPE), area_xml("Kyiv Oblast")], "outline"),
        ([area_xml("Mountain passes")], "none"),
    ],
)
def test_alert_placement(areas, placement):
    assert ua_feature(cap_xml("a2", areas))["properties"]["placement"] == placement


class FakeWeb:
    def __init__(self, pages):
        self.pages = pages

    def __call__(self, url, accept, timeout):
        return self.pages[url]


def test_build_writes_area_features_and_region_summaries(tmp_path):
    xml = cap_xml(
        "urn:a3",
        [
            area_xml("Valley", polygon=SHAPE),
            area_xml("Kyiv Oblast", ["UA-32"]),
            area_xml("Mountain passes"),
        ],
        severity="Extreme",
    )
    rss = (
        '<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>'
        "<item><title>a</title><link>https://feeds.test/a3.xml</link>"
        f"<pubDate>{(NOW - timedelta(hours=1)).strftime('%a, %d %b %Y %H:%M:%S +0000')}"
        "</pubDate></item></channel></rss>"
    )
    (tmp_path / "sources.json").write_text(json.dumps(SOURCE_LIST))
    web = FakeWeb({"https://feeds.test/ua.xml": rss, "https://feeds.test/a3.xml": xml})
    status = fetch.build(
        tmp_path / "data", str(tmp_path / "sources.json"), get=web, now=NOW
    )
    data = tmp_path / "data"
    alerts = json.loads((data / "alerts.geojson").read_text())
    areas = json.loads((data / "areas.geojson").read_text())
    summary = json.loads((data / "regions.json").read_text())

    assert status["areas"] == {"outline": 1, "code": 1, "name": 0, "none": 1}
    # The internal per-area geometry is not repeated in alerts.geojson.
    assert "_geometry" not in json.dumps(alerts)
    feats = areas["features"]
    alert_id = alerts["features"][0]["properties"]["id"]
    assert [a["id"] for a in feats] == [f"{alert_id}#{n}" for n in range(3)]
    assert {a["properties"]["alert_id"] for a in feats} == {alert_id}
    assert feats[0]["geometry"]["type"] in ("Polygon", "MultiPolygon")
    assert feats[1]["geometry"] is None
    assert feats[1]["properties"]["region_ids"] == ["UA-32"]
    assert feats[1]["properties"]["geocodes"][0]["value"] == "UA-32"
    assert feats[2]["properties"]["match"] == "none"
    assert summary["regions"]["UA-32"]["severity"] == "Extreme"
    assert summary["countries"]["UA"]["alerts"] == 1
