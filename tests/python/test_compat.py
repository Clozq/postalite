"""postalite.compat mirrors pypostal (F09): its README examples run with only the import changed."""

from __future__ import annotations

import inspect
from typing import Any

import postalite
from postalite.compat import expand as compat_expand
from postalite.compat.expand import IGNORED_OPTIONS, expand_address
from postalite.compat.parser import parse_address


def test_pypostal_readme_expand_example() -> None:
    # pypostal README: expand_address('Quatre vingt douze Ave des Champs-Élysées')
    out = expand_address("Quatre vingt douze Ave des Champs-Élysées")
    assert isinstance(out, list) and out and all(isinstance(s, str) for s in out)
    assert "avenue des champs elysees" in out[0]


def test_pypostal_readme_parse_example() -> None:
    # pypostal README: parse_address('The Book Club 100-106 Leonard St Shoreditch London EC2A
    # 4RH, United Kingdom'); values agree except the suburb (see the README's differences).
    out = parse_address(
        "The Book Club 100-106 Leonard St Shoreditch London EC2A 4RH, United Kingdom"
    )
    assert all(isinstance(v, str) and isinstance(label, str) for v, label in out)
    got = dict((label, v) for v, label in out)
    assert got["house"] == "the book club"
    assert got["house_number"] == "100-106"
    assert got["city"] == "london"
    assert got["postcode"] == "ec2a 4rh"
    assert got["country"] == "united kingdom"


def test_parse_takes_language_and_country_positionally_and_by_keyword() -> None:
    text = "123 Main St, Springfield, IL 62704"
    expected = postalite.parse_address(text)
    assert parse_address(text, "en", "us") == expected
    assert parse_address(text, language="en", country="us") == expected


def test_every_libpostal_expand_option_is_accepted() -> None:
    text = "123 Main St"
    base = expand_address(text)
    params = inspect.signature(expand_address).parameters
    assert set(IGNORED_OPTIONS) == set(params) - {"address", "languages"}
    assert expand_address(text, address_components=compat_expand.ADDRESS_ALL) == base
    flags: dict[str, Any] = {
        name: False for name in IGNORED_OPTIONS if name != "address_components"
    }
    for name, value in flags.items():
        assert expand_address(text, **{name: value}) == base, name
    assert expand_address(text, None, compat_expand.ADDRESS_ANY, *[False] * 18) == base
    assert expand_address(text, ["en"]) == postalite.expand_address(text, ["en"])
    assert expand_address(text, languages=("en",)) == postalite.expand_address(text, ["en"])


def test_component_flags_match_libpostal() -> None:
    assert compat_expand.ADDRESS_NONE == 0
    assert compat_expand.ADDRESS_HOUSE_NUMBER == 1 << 2
    assert compat_expand.ADDRESS_POSTAL_CODE == 1 << 14
    assert compat_expand.ADDRESS_ALL == (1 << 16) - 1


def test_other_languages_keep_their_words_and_us_spanish_names_expand() -> None:
    assert expand_address("12 Rue de la Paix, 75002 Paris")[0] == "12 rue de la paix 75002 paris"
    paris = expand_address("35 Avenue de la République, 75011 Paris")[0]
    assert paris == "35 avenue de la republique 75011 paris"
    assert expand_address("Plaza de España 1")[0].startswith("plaza de espana")
    camino = expand_address("4000 El Camino Real Ste 200, Palo Alto, CA 94306")[0]
    assert camino == "4000 el camino real suite 200 palo alto california 94306"
    assert expand_address("123 Main St", "en") == expand_address("123 Main St", ["en"])
    first = expand_address("Calle de Alcalá 45, 28014 Madrid")[0]
    assert first == "calle de alcala 45 28014 madrid"
