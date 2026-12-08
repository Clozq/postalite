"""Scoring: values are compared after light normalization (case, punctuation, spaces)."""

from __future__ import annotations

import math
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from bench.evalset import LABELS


def light(value: str) -> str:
    """NFKC, casefold, every non-alphanumeric character becomes a space, spaces collapse."""
    text = unicodedata.normalize("NFKC", value).casefold()
    return " ".join("".join(ch if ch.isalnum() else " " for ch in text).split())


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def add(self, other: Counts) -> None:
        self.tp += other.tp
        self.fp += other.fp
        self.fn += other.fn

    @property
    def precision(self) -> float:
        return self.tp / (self.tp + self.fp) if self.tp + self.fp else 0.0

    @property
    def recall(self) -> float:
        return self.tp / (self.tp + self.fn) if self.tp + self.fn else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p + r else 0.0


def score_record(
    truth: Mapping[str, str], predicted: Mapping[str, str], labels: Sequence[str] = LABELS
) -> tuple[dict[str, Counts], bool]:
    """Per-label counts for one address, and whether every label was right.

    A wrong value counts once as a false positive and once as a false negative.
    Predicted labels outside ``labels`` are not scored.
    """
    out: dict[str, Counts] = {}
    for label in labels:
        t = light(truth.get(label, ""))
        p = light(predicted.get(label, ""))
        c = Counts()
        if t and p:
            if t == p:
                c.tp = 1
            else:
                c.fp = c.fn = 1
        elif t:
            c.fn = 1
        elif p:
            c.fp = 1
        out[label] = c
    exact = all(c.fp == 0 and c.fn == 0 for c in out.values())
    return out, exact


@dataclass
class Score:
    """Totals over a set."""

    labels: dict[str, Counts] = field(default_factory=lambda: {label: Counts() for label in LABELS})
    records: int = 0
    exact: int = 0

    def add(self, per_label: Mapping[str, Counts], exact: bool) -> None:
        for label, c in per_label.items():
            self.labels.setdefault(label, Counts()).add(c)
        self.records += 1
        self.exact += int(exact)

    @property
    def micro(self) -> Counts:
        total = Counts()
        for c in self.labels.values():
            total.add(c)
        return total

    @property
    def exact_match(self) -> float:
        return self.exact / self.records if self.records else 0.0


def percentile(values: Iterable[float], q: float) -> float:
    """Nearest-rank percentile; ``q`` in (0, 100]."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return ordered[rank - 1]
