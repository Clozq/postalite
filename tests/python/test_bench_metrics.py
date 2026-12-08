"""Scoring rules for the benchmark."""

from __future__ import annotations

import pytest

from bench.metrics import Counts, Score, light, percentile, score_record


def test_light_normalization() -> None:
    assert light("  12-B, Main ST. ") == "12 b main st"
    assert light("Ｍａｉｎ") == "main"
    assert light("Straße") == "strasse"
    assert light("Café") == "café"


def test_exact_record() -> None:
    truth = {"house_number": "12", "road": "Main St", "postcode": "12345"}
    per, exact = score_record(
        truth, {"house_number": "12", "road": "main st.", "postcode": "12345"}
    )
    assert exact
    assert per["road"] == Counts(tp=1)
    assert per["unit"] == Counts()


def test_wrong_missing_and_extra() -> None:
    truth = {"house_number": "12", "road": "Main St", "city": "Austin"}
    per, exact = score_record(
        truth, {"house_number": "12", "road": "Main", "unit": "4", "country": "us"}
    )
    assert not exact
    assert per["road"] == Counts(fp=1, fn=1)
    assert per["city"] == Counts(fn=1)
    assert per["unit"] == Counts(fp=1)
    assert "country" not in per


def test_score_totals() -> None:
    s = Score()
    s.add(*score_record({"road": "A"}, {"road": "A"}))
    s.add(*score_record({"road": "A"}, {"road": "B"}))
    assert s.records == 2 and s.exact == 1
    assert s.labels["road"] == Counts(tp=1, fp=1, fn=1)
    assert s.micro.precision == pytest.approx(0.5)
    assert s.micro.f1 == pytest.approx(0.5)
    assert s.exact_match == pytest.approx(0.5)


def test_empty_counts_are_zero() -> None:
    assert Counts().f1 == 0.0


def test_percentile() -> None:
    values = [float(v) for v in range(1, 101)]
    assert percentile(values, 50) == 50.0
    assert percentile(values, 95) == 95.0
    assert percentile([], 50) == 0.0
