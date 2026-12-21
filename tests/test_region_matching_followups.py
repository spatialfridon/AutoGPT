"""AGPT-74: region matching review follow-ups. No network."""

import pytest

from cap_alerts.regions import RegionIndex, is_region_scheme

INDEX = RegionIndex(
    [
        {"id": "US-TX", "cc": "US", "name": "Texas", "codes": ["US-TX", "US48"]},
        {"id": "US-CA", "cc": "US", "name": "California", "codes": ["US-CA", "US06"]},
        {"id": "ES-CL", "cc": "ES", "name": "Castilla y León", "codes": ["ES-CL"]},
        {"id": "ES-MD", "cc": "ES", "name": "Madrid", "codes": ["ES-MD"]},
        {"id": "HR-21", "cc": "HR", "name": "Grad Zagreb", "codes": ["HR-21"]},
        {"id": "HR-10", "cc": "HR", "name": "Virovitica", "codes": ["HR-10"]},
        {"id": "HR-07", "cc": "HR", "name": "Bjelovar i Bilogora", "codes": ["HR-07"]},
        {"id": "DE-BW", "cc": "DE", "name": "Baden-Württemberg", "codes": ["DE-BW"]},
        {"id": "DE-NW", "cc": "DE", "name": "Nordrhein und Westfalen", "codes": []},
        {"id": "FR-ARA", "cc": "FR", "name": "Auvergne et Rhône", "codes": []},
        {"id": "FR-BRE", "cc": "FR", "name": "Bretagne", "codes": []},
    ]
)


def place(cc, name, geocodes=()):
    return INDEX.place(cc, {"name": name, "geocodes": list(geocodes)})


# 1. Only region schemes match region codes --------------------------------------
@pytest.mark.parametrize(
    "scheme",
    [
        "ISO 3166-2",
        "iso3166-2",
        "http://www.iso.org/iso/country_codes.html",
        "HASC",
        "FIPS",
        "NUTS2",
    ],
)
def test_region_schemes_are_recognised(scheme):
    assert is_region_scheme(scheme)


@pytest.mark.parametrize(
    "scheme", ["SAME", "UGC", "WARNCELLID", "postcode", "EMMA_ID", "", "FI-kuntanumero"]
)
def test_other_schemes_are_not_region_schemes(scheme):
    assert not is_region_scheme(scheme)


def test_numeric_same_code_never_matches_a_region_code():
    # "48" is Texas's FIPS number, but here it is a SAME/postcode value.
    for scheme in ("SAME", "postcode", "WARNCELLID"):
        assert place("US", "Somewhere", [{"name": scheme, "value": "US48"}]) == {
            "match": "none",
            "region_ids": [],
        }


def test_fips_scheme_matches():
    got = place("US", "Somewhere", [{"name": "FIPS", "value": "US48"}])
    assert got == {"match": "code", "region_ids": ["US-TX"]}


def test_iso_url_scheme_matches():
    geocode = {"name": "http://www.iso.org/iso/country_codes.html", "value": "US-CA"}
    assert place("US", "x", [geocode]) == {"match": "code", "region_ids": ["US-CA"]}


def test_own_country_iso_code_matches_under_an_unknown_scheme_name():
    got = place("ES", "x", [{"name": "ISO", "value": "ES-MD"}])
    assert got == {"match": "code", "region_ids": ["ES-MD"]}


# 2. List words inside region names ----------------------------------------------
@pytest.mark.parametrize(
    "cc,name,rid",
    [
        ("ES", "Castilla y León", "ES-CL"),
        ("HR", "Bjelovar i Bilogora", "HR-07"),
        ("DE", "Nordrhein und Westfalen", "DE-NW"),
        ("FR", "Auvergne et Rhône", "FR-ARA"),
    ],
)
def test_names_with_list_words_are_not_split(cc, name, rid):
    assert place(cc, name) == {"match": "name", "region_ids": [rid]}


def test_list_of_regions_with_a_list_word_name():
    got = place("ES", "Castilla y León, Madrid")
    assert got == {"match": "name", "region_ids": ["ES-CL", "ES-MD"]}


def test_list_joined_by_a_list_word_is_split():
    got = place("HR", "Grad Zagreb i Virovitica")
    assert got == {"match": "name", "region_ids": ["HR-10", "HR-21"]}


def test_unknown_part_makes_the_whole_list_unmatched():
    assert place("FR", "Bretagne et Normandie")["match"] == "none"
