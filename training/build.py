"""Build labelled examples from the cache: no network, the same bytes for the same seed.

Every base record becomes one example. Its random draws come from a generator seeded with the
build seed and the record id, so an example does not depend on the machine, the order of the
cache or any other record.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from bench.render import render
from bench.split import usable_for_training
from training.cache import Base, base_path, read_base, update_manifest, write_jsonl_gz
from training.layout import Address, realize, span_problems
from training.noise import apply_noise

SEED = 20261208
COUNTRIES = ("US", "GB", "CA", "AU", "IN", "DE", "FR", "ES", "IT", "BR")
# Base files that make_data fetches itself; the others are written by the bench builders with
# --train-cache (see training/README.md).
FETCHED = ("US", "GB")


def examples_path(cache: Path) -> Path:
    return cache / "examples.jsonl.gz"


def make_example(base: Base, seed: int) -> dict[str, Any] | None:
    """One labelled example, or None when the record cannot be rendered cleanly."""
    rng = random.Random(f"{seed}:{base.id}")
    _, comps = render(base.id, base.country, base.parts)
    addr = Address(base.country, dict(comps))
    apply_noise(addr, rng)
    text, tokens = realize(addr)
    if not tokens or span_problems(text, tokens):
        return None
    return {
        "id": base.id,
        "country": base.country,
        "source": base.source,
        "licence": base.licence,
        "input": text,
        "tokens": tokens,
        "noise": addr.noise,
    }


def build(cache: Path, seed: int, held_out: frozenset[str]) -> dict[str, Any]:
    """Writes the examples file and its manifest entry; returns that entry."""
    counts: Counter[str] = Counter()
    dropped: Counter[str] = Counter()

    def rows() -> Iterator[dict[str, Any]]:
        for country in COUNTRIES:
            if not base_path(cache, country).exists():  # make_data insists on every country
                continue
            for base in read_base(cache, country):
                _, comps = render(base.id, base.country, base.parts)
                if not usable_for_training(base.id, comps, held_out):
                    dropped["held_out"] += 1
                    continue
                example = make_example(base, seed)
                if example is None:
                    dropped["render"] += 1
                    continue
                counts[country] += 1
                yield example

    sha, total = write_jsonl_gz(examples_path(cache), rows())
    entry = {
        "seed": seed,
        "rows": total,
        "sha256": sha,
        "per_country": dict(sorted(counts.items())),
        "dropped": dict(sorted(dropped.items())),
    }
    update_manifest(cache, "examples", entry)
    return entry
