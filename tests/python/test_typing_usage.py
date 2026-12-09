"""Every public function used with its real types; strict mypy checks this file (F09)."""

from __future__ import annotations

import postalite
from postalite.compat.expand import expand_address as compat_expand
from postalite.compat.parser import parse_address as compat_parse


def test_public_api_types() -> None:
    parsed: list[tuple[str, str]] = postalite.parse_address("1 Main St", country="us")
    expanded: list[str] = postalite.expand_address("1 Main St", languages=["en"])
    result: postalite.MatchResult = postalite.match("1 Main St", "1 Main Street")
    verdict: str = result.verdict
    score: float = result.score
    reasons: list[tuple[str, str, str, str]] = result.reasons
    clusters: list[list[int]] = postalite.dedupe(["1 Main St", "1 Main Street"])
    whitespace: str = postalite.normalize_whitespace(" a  b ")
    version: str = postalite.__version__
    compat: list[tuple[str, str]] = compat_parse("1 Main St", None, "us")
    forms: list[str] = compat_expand("1 Main St", ["en"], latin_ascii=False)
    assert parsed and expanded and verdict and score >= 0 and reasons and clusters
    assert whitespace == "a b" and version and compat and forms
