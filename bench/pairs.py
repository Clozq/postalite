"""Pair set for matching (F08): labelled address pairs built from the held-out eval sets.

Positives are an eval record and a typed rewrite of it (``bench.build.messy``: lower case, no
commas, street type, a typo in the street, a dropped city or postcode, unit format, state spelled
out). Hard negatives are the same record with the house number moved a little, the unit changed or
dropped, or the street swapped for another on the same number, and a neighbour on the same street;
half of them are also rewritten, so a negative is not simply a different string. Records are split
into dev and test halves by id, so tuning on dev never sees a test address.

Nothing here touches training data: every input comes from ``bench/data/<cc>/eval.jsonl``.
"""

from __future__ import annotations

import hashlib
import random
import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from bench.build.messy import messy_record
from bench.evalset import Record, load
from bench.render import compose

ROOT = Path(__file__).resolve().parents[1]
SEED = 20261208
PER_COUNTRY = 300
COUNTRIES = ("us", "gb", "ca", "au", "in", "de", "fr", "es", "it", "br")


@dataclass(frozen=True)
class Pair:
    country: str
    a: str
    b: str
    same: bool
    kind: str  # rewrite | number | unit | unit_dropped | street | neighbour
    half: str  # dev | test


def half(record_id: str) -> str:
    # sha256, not md5: eval-bucket ids all have an md5 divisible by 100 (bench.split).
    return (
        "dev" if int(hashlib.sha256(record_id.encode()).hexdigest()[-8:], 16) % 2 == 0 else "test"
    )


def _key(record_id: str) -> str:
    return hashlib.sha256(record_id.encode()).hexdigest()


def _moved_number(number: str, rng: random.Random) -> str | None:
    m = re.search(r"\d+", number)
    if not m:
        return None
    value = int(m.group()) + rng.choice((-4, -2, 2, 4))
    if value <= 0:
        value = int(m.group()) + 2
    return number[: m.start()] + str(value) + number[m.end() :]


def _other_unit(unit: str) -> str:
    m = re.search(r"\d+", unit)
    if m:
        return unit[: m.start()] + str(int(m.group()) + 1) + unit[m.end() :]
    return unit[:-1] + ("B" if unit[-1:] != "B" else "C")


def _rewrite(record: Record, rng: random.Random) -> str:
    made = messy_record(record, rng)
    return made[0].input if made else record.input


def _variant(record: Record, comps: dict[str, str], rng: random.Random) -> str:
    changed = Record(
        record.id, record.country, compose(record.country, comps), comps, "", record.licence
    )
    return _rewrite(changed, rng) if rng.random() < 0.5 else changed.input


def pairs_for(records: list[Record], per_country: int, seed: int) -> Iterator[Pair]:
    """The pairs one country's eval records give, in a fixed order."""
    if not records:
        return
    cc = records[0].country
    picked = sorted(records, key=lambda r: _key(r.id))[:per_country]
    by_road: dict[str, list[Record]] = defaultdict(list)
    for r in records:
        by_road[r.components.get("road", "").lower()].append(r)
    for i, r in enumerate(picked):
        rng = random.Random(f"{seed}:{r.id}")
        h = half(r.id)
        c = dict(r.components)
        yield Pair(cc, r.input, _rewrite(r, rng), True, "rewrite", h)
        number = c.get("house_number")
        moved = _moved_number(number, rng) if number else None
        if moved:
            yield Pair(
                cc, r.input, _variant(r, {**c, "house_number": moved}, rng), False, "number", h
            )
        if c.get("unit"):
            other = _other_unit(c["unit"])
            yield Pair(cc, r.input, _variant(r, {**c, "unit": other}, rng), False, "unit", h)
            dropped = {k: v for k, v in c.items() if k != "unit"}
            yield Pair(cc, r.input, _variant(r, dropped, rng), False, "unit_dropped", h)
        donor = picked[(i + 1) % len(picked)]
        road = donor.components.get("road")
        if road and number and road.lower() != c.get("road", "").lower():
            yield Pair(cc, r.input, _variant(r, {**c, "road": road}, rng), False, "street", h)
        neighbours = [
            n
            for n in by_road.get(c.get("road", "").lower(), [])
            if n.id != r.id
            and n.components.get("house_number") != number
            and n.components.get("city") == c.get("city")
        ]
        if neighbours and number:
            n = min(neighbours, key=lambda x: _key(x.id))
            yield Pair(cc, r.input, n.input, False, "neighbour", h)


def build(per_country: int = PER_COUNTRY, seed: int = SEED) -> list[Pair]:
    out: list[Pair] = []
    for cc in COUNTRIES:
        path = ROOT / "bench" / "data" / cc / "eval.jsonl"
        out.extend(pairs_for(list(load(path)), per_country, seed))
    return out


def synthetic_list(n: int, seed: int = SEED) -> tuple[list[str], list[tuple[int, ...]]]:
    """``n`` addresses for a timed dedupe: eval records, some with typed duplicates and some with
    near neighbours (a moved house number). Returns the list and the duplicate groups (positions)
    that dedupe should keep together."""
    rng = random.Random(seed)
    records = [r for cc in COUNTRIES for r in load(ROOT / "bench" / "data" / cc / "eval.jsonl")]
    rng.shuffle(records)
    addresses: list[str] = []
    groups: list[tuple[int, ...]] = []
    i = 0
    while len(addresses) < n:
        r = records[i % len(records)]
        i += 1
        if i > len(records):  # second pass: new addresses, moved numbers
            moved = _moved_number(r.components.get("house_number", ""), rng)
            if not moved:
                continue
            c = {**r.components, "house_number": moved}
            r = Record(r.id, r.country, compose(r.country, c), c, r.source, r.licence)
        start = len(addresses)
        addresses.append(r.input)
        if rng.random() < 0.2:
            addresses.append(_rewrite(r, rng))
            groups.append((start, start + 1))
    return addresses[:n], [g for g in groups if g[-1] < n]
