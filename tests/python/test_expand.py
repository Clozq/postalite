from typing import Any

import postalite
import pytest
from golden import cases

ALL = cases("expand_address_generated.jsonl") + cases("expand_address_cases.jsonl")


@pytest.mark.parametrize("case", ALL, ids=lambda c: repr(c["input"])[:60])
def test_golden(case: dict[str, Any]) -> None:
    got = postalite.expand_address(case["input"])
    first = case["expected"]["first"]
    assert (got[0] if got else "") == first
    for variant in case["expected"]["contains"]:
        assert variant in got
    assert len(got) <= 16


def test_counts_meet_the_card() -> None:
    generated = cases("expand_address_generated.jsonl")
    assert sum(c["country"] == "us" for c in generated) >= 200
    assert sum(c["country"] == "gb" for c in generated) >= 100


@pytest.mark.parametrize("text", ["", "   ", "\x00\x01", "🏠" * 50, "Main St " * 1300])
def test_odd_input_never_errors(text: str) -> None:
    result = postalite.expand_address(text)
    assert isinstance(result, list)
    assert len(result) <= 16


def test_languages_argument() -> None:
    assert postalite.expand_address("12 Main St", languages=["en"])[0] == "12 main street"
    assert postalite.expand_address("12 Main St", languages=["xx"]) == ["12 main st"]
