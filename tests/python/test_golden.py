import postalite
import pytest
from golden import cases


@pytest.mark.parametrize(
    "case", cases("normalize_whitespace.jsonl"), ids=lambda c: repr(c["input"])
)
def test_normalize_whitespace(case: dict[str, str]) -> None:
    assert case["fn"] == "normalize_whitespace"
    assert postalite.normalize_whitespace(case["input"]) == case["expected"]


@pytest.mark.parametrize("case", cases("parse_address.jsonl"), ids=lambda c: repr(c["input"]))
def test_parse_address(case: dict[str, object]) -> None:
    assert case["fn"] == "parse_address"
    expected = [tuple(pair) for pair in case["expected"]]  # type: ignore[attr-defined]
    country = str(case["country"]) if case.get("country") else None
    assert postalite.parse_address(str(case["input"]), country=country) == expected


@pytest.mark.parametrize("case", cases("match.jsonl"), ids=lambda c: f"{c['a']!r} vs {c['b']!r}")
def test_match(case: dict[str, object]) -> None:
    assert case["fn"] == "match"
    country = str(case["country"]) if case.get("country") else None
    a, b = str(case["a"]), str(case["b"])
    assert postalite.match(a, b, country=country).verdict == case["expected"]
    assert postalite.match(b, a, country=country).verdict == case["expected"]
