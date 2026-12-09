"""F13 T1, T2: a dash standing alone separates words like a space; where both sides get the same
label, the value keeps it."""

from __future__ import annotations

import postalite
import pytest

BR = "Rua Professor Oswaldo Sobanski, 92, Caroline, Mallet - PR, 84570-000"


@pytest.mark.parametrize("country", ["BR", None])
@pytest.mark.parametrize("dash", ["-", "–", "—"])
def test_city_dash_state_splits(country: str | None, dash: str) -> None:
    parts = postalite.parse_address(BR.replace(" - ", f" {dash} "), country=country)
    assert ("mallet", "city") in parts
    assert ("pr", "state") in parts
    assert all(dash not in value.split() for value, _ in parts)


def test_same_label_on_both_sides_keeps_the_dash() -> None:
    parts = postalite.parse_address("25 - 27 High Street, Seaford, BN25 1PA", country="GB")
    assert ("25 - 27", "house_number") in parts
    typed = postalite.parse_address("25 \u2013 27 High Street, Seaford, BN25 1PA", country="GB")
    assert ("25 \u2013 27", "house_number") in typed
    road = postalite.parse_address("743 Tamborine - Oxenford Road, Upper Coomera QLD 4209")
    assert ("tamborine - oxenford road", "road") in road


def test_dashes_inside_words_are_unchanged() -> None:
    parts = postalite.parse_address("Rua Santos Dumont, 500-A, Centro, Mallet, 84570-000")
    values = [value for value, _ in parts]
    assert "500-a" in values
    assert ("84570-000", "postcode") in parts
