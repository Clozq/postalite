"""T2: every runner's label mapping, on fixed outputs captured from each tool."""

from __future__ import annotations

import pytest

from bench.runners import ALL, get
from bench.runners.base import components, map_tags
from bench.runners.deepparse import DEEPPARSE_LABELS, map_deepparse
from bench.runners.libpostal import map_libpostal
from bench.runners.usaddress import USADDRESS_LABELS, map_usaddress

KNOWN_LABELS = {
    "house",
    "house_number",
    "road",
    "unit",
    "city",
    "state",
    "postcode",
    "country",
    "po_box",
}


def test_libpostal_is_identity() -> None:
    # Captured from postal 1.1.11 on an M3 Ultra.
    out = [
        ("781", "house_number"),
        ("franklin ave", "road"),
        ("brooklyn", "city_district"),
        ("ny", "state"),
    ]
    assert map_libpostal(out) == out
    assert map_libpostal([(" ", "road")]) == []


def test_usaddress_mapping() -> None:
    tokens = [
        ("123", "AddressNumber"),
        ("N", "StreetNamePreDirectional"),
        ("Main", "StreetName"),
        ("St", "StreetNamePostType"),
        ("Apt", "OccupancyType"),
        ("4B,", "OccupancyIdentifier"),
        ("Austin,", "PlaceName"),
        ("TX", "StateName"),
        ("78701-1234", "ZipCode"),
    ]
    assert components(map_usaddress(tokens)) == {
        "house_number": "123",
        "road": "N Main St",
        "unit": "Apt 4B",
        "city": "Austin",
        "state": "TX",
        "postcode": "78701-1234",
    }


def test_usaddress_drops_unmapped_tags() -> None:
    assert map_usaddress([("&", "IntersectionSeparator"), ("x", "NotAddress")]) == []


def test_deepparse_mapping() -> None:
    tokens = [
        ("350", "StreetNumber"),
        ("rue", "StreetName"),
        ("des", "StreetName"),
        ("lilas", "StreetName"),
        ("ouest", "Orientation"),
        ("quebec", "Municipality"),
        ("city", "Municipality"),
        ("quebec", "Province"),
        ("g1l", "PostalCode"),
        ("1b6", "PostalCode"),
        ("", "EOS"),
    ]
    assert components(map_deepparse(tokens)) == {
        "house_number": "350",
        "road": "rue des lilas ouest",
        "city": "quebec city",
        "state": "quebec",
        "postcode": "g1l 1b6",
    }


def test_deepparse_empty_tags_are_dropped() -> None:
    # deepparse 1.0 reports tags it did not use with a None token.
    tokens = [("123", "StreetNumber"), (None, "Orientation"), (None, "EOS")]
    assert map_deepparse(tokens) == [("123", "house_number")]


def test_maps_only_target_known_labels() -> None:
    assert set(USADDRESS_LABELS.values()) <= KNOWN_LABELS
    assert set(DEEPPARSE_LABELS.values()) <= KNOWN_LABELS


def test_repeated_label_is_joined_in_order() -> None:
    pairs = map_tags([("1", "A"), ("x", "B"), ("2", "A")], {"A": "unit", "B": "road"})
    assert pairs == [("1", "unit"), ("x", "road"), ("2", "unit")]
    assert components(pairs) == {"unit": "1 2", "road": "x"}


def test_runner_registry() -> None:
    names = [cls.name for cls in ALL]
    assert names == ["postalite", "libpostal", "usaddress", "deepparse"]
    assert get("usaddress").supports("us") and not get("usaddress").supports("GB")
    assert get("libpostal").supports("GB")


def test_postalite_slot_waits_for_the_parser() -> None:
    import postalite

    assert get("postalite").available() == hasattr(postalite, "parse_address")


def test_install_size_is_none_without_model_folders(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("BENCH_LIBPOSTAL_PREFIX", "BENCH_LIBPOSTAL_DATA", "BENCH_DEEPPARSE_CACHE"):
        monkeypatch.delenv(var, raising=False)
    assert get("libpostal").install_bytes() is None
    assert get("deepparse").install_bytes() is None
    monkeypatch.setenv("BENCH_LIBPOSTAL_PREFIX", "/nonexistent")
    assert get("libpostal").install_bytes() is None
