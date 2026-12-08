import postalite
import pytest
from golden import cases


@pytest.mark.parametrize(
    "case", cases("normalize_whitespace.jsonl"), ids=lambda c: repr(c["input"])
)
def test_normalize_whitespace(case: dict[str, str]) -> None:
    assert case["fn"] == "normalize_whitespace"
    assert postalite.normalize_whitespace(case["input"]) == case["expected"]
