"""QA for AGPT-74 (PR #36): acceptance criteria and edge cases. No network."""

import pathlib
import socket

import pytest

from cap_alerts.regions import RegionIndex, is_region_code, is_region_scheme

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX = RegionIndex(
    [
        {"id": "US-TX", "cc": "US", "name": "Texas", "codes": ["US-TX", "US48"]},
        {"id": "ES-CL", "cc": "ES", "name": "Castilla y León", "codes": ["ES-CL"]},
        {"id": "ES-MD", "cc": "ES", "name": "Madrid", "codes": ["ES-MD"]},
    ]
)


def place(cc, area):
    return INDEX.place(cc, area)


# AC1
@pytest.mark.parametrize("scheme", [None, "", "SAME", "EMMA_ID", "postcode"])
def test_ac1_non_region_scheme_with_plain_value_is_not_region_code(scheme):
    assert not is_region_code("US", {"name": scheme, "value": "48"})


def test_ac1_iso_shaped_value_of_another_country_is_not_accepted():
    assert not is_region_code("US", {"name": "cell", "value": "ES-MD"})


def test_ac1_missing_value_and_empty_country():
    assert not is_region_code("US", {"name": "cell"})
    assert not is_region_code("", {"name": "cell", "value": "ES-MD"})


def test_ac1_nuts_and_hasc_match():
    assert is_region_scheme("NUTS2") and is_region_scheme("HASC")


def test_ac1_geocode_with_unknown_scheme_is_skipped_in_place():
    got = place("US", {"name": "x", "geocodes": [{"name": "SAME", "value": "US48"}]})
    assert got["match"] == "none"


# AC2
@pytest.mark.parametrize("name", ["", None, " , ", "y", " i "])
def test_ac2_empty_or_only_list_words_do_not_match(name):
    assert place("ES", {"name": name, "geocodes": []})["match"] == "none"


def test_ac2_single_known_region_in_list_is_not_a_list():
    assert place("ES", {"name": "Madrid, Atlantis", "geocodes": []})["match"] == "none"


def test_ac2_upper_case_list_word_does_not_crash():
    got = place("US", {"name": "Texas AND Texas", "geocodes": []})
    assert got["match"] in ("none", "name")


def test_ac2_whole_name_wins_over_split():
    got = place("ES", {"name": "Castilla y León; Madrid", "geocodes": []})
    assert got == {"match": "name", "region_ids": ["ES-CL", "ES-MD"]}


# AC3
def test_ac3_duplication_is_documented():
    text = (ROOT / "docs/ops/DEPLOYMENT.md").read_text(encoding="utf-8")
    assert "areas.geojson" in text and "alerts.geojson" in text
    assert "MB" in text and "Accepted" in text


# AC4
def test_ac4_matching_needs_no_network(monkeypatch):
    def deny(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(socket, "socket", deny)
    assert place("ES", {"name": "Castilla y León", "geocodes": []})["match"] == "name"
