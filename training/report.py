"""Label coverage and a spot-check of random examples."""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from training.cache import read_jsonl_gz
from training.layout import TRAIN_LABELS, span_problems


def coverage(path: Path) -> dict[str, Any]:
    """Examples per country that carry each label, plus how often each noise change was used."""
    labels: dict[str, Counter[str]] = defaultdict(Counter)
    noise: Counter[str] = Counter()
    rows: Counter[str] = Counter()
    for ex in read_jsonl_gz(path):
        rows[ex["country"]] += 1
        labels[ex["country"]].update({t[2] for t in ex["tokens"]})
        noise.update(ex["noise"])
    return {
        "rows": dict(sorted(rows.items())),
        "labels": {c: {label: labels[c][label] for label in TRAIN_LABELS} for c in sorted(labels)},
        "noise": dict(sorted(noise.items())),
    }


#: Labels each country's examples must use (GB addresses carry no state; US data has no
#: building names or suburbs, and PO boxes are a US form).
EXPECTED: dict[str, tuple[str, ...]] = {
    "US": ("house_number", "road", "unit", "po_box", "city", "state", "postcode", "country"),
    "GB": ("house", "house_number", "road", "unit", "suburb", "city", "postcode", "country"),
    "CA": ("house_number", "road", "unit", "city", "state", "postcode", "country"),
    "AU": ("house_number", "road", "unit", "city", "state", "postcode", "country"),
    "IN": ("house_number", "road", "city", "state", "postcode", "country"),
    "DE": ("house_number", "road", "city", "postcode", "country"),
    "FR": ("house_number", "road", "city", "postcode", "country"),
    "ES": ("house_number", "road", "city", "postcode", "country"),
    "IT": ("house_number", "road", "city", "country"),  # ANNCSU rows carry no postcode
    "BR": ("house_number", "road", "city", "state", "postcode", "country"),
}


def missing_labels(report: dict[str, Any]) -> list[str]:
    """``country:label`` for every expected label a built country has no examples of."""
    missing = []
    for country, counts in report["labels"].items():
        for label in EXPECTED.get(country, TRAIN_LABELS):
            if not counts.get(label):
                missing.append(f"{country}:{label}")
    return missing


def spot_check(path: Path, n: int = 200, seed: int = 0) -> dict[str, Any]:
    """Checks ``n`` random examples: their tokens must label their input exactly."""
    total = sum(1 for _ in read_jsonl_gz(path))
    picks = set(random.Random(seed).sample(range(total), min(n, total)))
    problems: dict[str, list[str]] = {}
    for i, ex in enumerate(read_jsonl_gz(path)):
        if i in picks:
            found = span_problems(ex["input"], [list(t) for t in ex["tokens"]])
            if found:
                problems[ex["id"]] = found
    return {"checked": len(picks), "problems": problems}
