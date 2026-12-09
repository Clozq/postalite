"""F08: the matching pair set and its report."""

from __future__ import annotations

from collections import Counter

from bench.match_report import precision_recall, tune
from bench.pairs import Pair, build, half, synthetic_list


def test_pairs_are_deterministic_and_cover_every_country_and_kind() -> None:
    pairs = build(per_country=20)
    assert pairs == build(per_country=20)
    assert {p.country for p in pairs} == {
        "US",
        "GB",
        "CA",
        "AU",
        "IN",
        "DE",
        "FR",
        "ES",
        "IT",
        "BR",
    }
    kinds = Counter(p.kind for p in pairs)
    assert {"rewrite", "zip4", "number", "number_dropped", "unit", "street", "place"} <= set(kinds)
    positives = ("rewrite", "zip4", "ordinal", "house_rewrite", "unit_number")
    assert all(p.same == (p.kind in positives) for p in pairs)
    assert all(p.a != p.b for p in pairs if p.kind == "rewrite")
    assert all(p.a != p.b for p in pairs if not p.same)


def test_halves_split_by_record() -> None:
    pairs = build(per_country=20)
    halves: dict[str, set[str]] = {}
    for p in pairs:  # an address never appears in both halves, on either side of a pair
        halves.setdefault(p.a, set()).add(p.half)
        if p.kind == "neighbour":
            halves.setdefault(p.b, set()).add(p.half)
    assert all(len(h) == 1 for h in halves.values())
    assert {half("x1"), half("x2"), half("x3"), half("x4")} <= {"dev", "test"}


def test_precision_recall_and_tuning() -> None:
    pos = Pair("US", "a", "b", True, "rewrite", "dev")
    neg = Pair("US", "a", "c", False, "number", "dev")
    rows = [(pos, 0.9, "same"), (neg, 0.8, "same"), (pos, 0.6, "unsure")]
    assert precision_recall(rows, 0.85) == {
        "precision": 1.0,
        "recall": 0.5,
        "tp": 1,
        "fp": 0,
        "fn": 1,
    }
    assert precision_recall(rows, 0.7)["fp"] == 1
    assert tune(rows) == 0.81  # the lowest grid value (0.50 up) reaching dev precision


def test_synthetic_list_has_known_duplicates() -> None:
    addresses, groups = synthetic_list(500, seed=3)
    assert len(addresses) == 500 and groups
    assert all(len(g) == 2 and g[1] == g[0] + 1 for g in groups)
