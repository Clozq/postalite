"""F08: match and dedupe from Python."""

from __future__ import annotations

import os
import time

import postalite
import pytest


def test_match_result_shape() -> None:
    r = postalite.match("10 Downing Street, London, SW1A 2AA", "10 downing st london sw1a2aa")
    assert r.verdict == "same" and 0.0 <= r.score <= 1.0
    assert all(len(reason) == 4 for reason in r.reasons)
    components = {reason[0]: reason[1] for reason in r.reasons}
    assert components["house_number"] == "agree" and components["road"] == "agree"
    assert postalite.match is postalite.match_addresses
    assert "same" in repr(r)


def test_number_and_unit_mismatches_are_different() -> None:
    a = "Flat 3, 12 High Street, Cambridge, CB2 1TN"
    r = postalite.match(a, "Flat 4, 12 High Street, Cambridge, CB2 1TN")
    assert r.verdict == "different"
    assert ("unit", "differ", "3", "4") in r.reasons
    assert postalite.match(a, "14 High Street, Cambridge, CB2 1TN").verdict == "different"
    assert postalite.match(a, "12 High Street, Cambridge, CB2 1TN").verdict != "same"


@pytest.mark.parametrize("text", ["", " ", ",,,", "\x00", "🏠", "1 Main St " * 500])
def test_garbage_never_raises(text: str) -> None:
    r = postalite.match(text, "1 Main St, Springfield, IL 62704")
    assert r.verdict in {"same", "different", "unsure"}


def test_thresholds_and_country_are_passed_through() -> None:
    a = b = "Hauptstraße 5, 10115 Berlin"
    assert postalite.match(a, b, country="de").verdict == "same"
    assert postalite.match(a, b, same_threshold=1.5).verdict != "same"


def test_dedupe_clusters_every_position_once() -> None:
    addresses = [
        "10 Downing Street, London, SW1A 2AA",
        "12 High St, Cambridge CB2 1TN",
        "10 downing st london sw1a2aa",
        "Flat 3, 12 High Street, Cambridge, CB2 1TN",
    ]
    clusters = postalite.dedupe(addresses)
    assert clusters == [[0, 2], [1], [3]]
    assert postalite.dedupe([]) == []


@pytest.mark.skipif(
    not os.environ.get("POSTALITE_DEDUPE_100K"), reason="timed check; set POSTALITE_DEDUPE_100K=1"
)
def test_dedupe_100k_under_60_seconds() -> None:
    from bench.pairs import synthetic_list

    addresses, groups = synthetic_list(100_000, seed=1)
    start = time.perf_counter()
    clusters = postalite.dedupe(addresses)
    elapsed = time.perf_counter() - start
    cluster_of = {pos: n for n, c in enumerate(clusters) for pos in c}
    assert sorted(cluster_of) == list(range(len(addresses)))
    kept = sum(len({cluster_of[p] for p in g}) == 1 for g in groups)
    assert elapsed < 60, elapsed
    assert kept / len(groups) >= 0.9
