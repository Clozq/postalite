"""Pair set for matching (F08): labelled address pairs built from the held-out eval sets.

Positives are an eval record and a typed rewrite of it (``bench.build.messy``: lower case, no
commas, street type, a typo in the street, a dropped city or postcode, unit format, state spelled
out), plus a ZIP+4 postcode (US), a spelled-out ordinal street, a GB house name typed two ways and
an AU/CA unit written into the number ("3/45" for "Unit 3, 45"). Hard negatives are the same record
with the house number moved a little or dropped, the unit changed or dropped, the street swapped
for another on the same number, one letter away ("Mill" for "Hill") or with its compass word
turned round ("N" for "S"), the place (city, postcode, state) swapped for another, a neighbour on
the same street, "3/45" run on as "345", and for a GB home known by name, another name or none;
half of them are also rewritten, so a negative is not simply a different string. Records are
split into dev and test halves by id, and a pair only ever uses records of one half, so tuning on
dev never sees a test address.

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
    kind: str  # positives: rewrite, zip4, ordinal, house_rewrite, unit_number; negatives:
    # number, number_dropped, unit, unit_dropped, street, near_street, direction, place,
    # neighbour, house_name, house_dropped, run_on_number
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


ORDINAL_WORDS = {
    "1st": "First", "2nd": "Second", "3rd": "Third", "4th": "Fourth", "5th": "Fifth",
    "6th": "Sixth", "7th": "Seventh", "8th": "Eighth", "9th": "Ninth", "10th": "Tenth",
    "11th": "Eleventh", "12th": "Twelfth",
}  # fmt: skip


FLIP = {
    "N": "S", "S": "N", "E": "W", "W": "E", "NE": "SW", "SW": "NE", "NW": "SE", "SE": "NW",
    "North": "South", "South": "North", "East": "West", "West": "East",
    "Nord": "Sud", "Sud": "Nord", "Est": "Ouest", "Ouest": "Est",
    "Norte": "Sur", "Sur": "Norte", "Este": "Oeste", "Oeste": "Este",
}  # fmt: skip


def _flipped_direction(road: str, country: str) -> str | None:
    """The road with its compass word turned round ("N Main St" → "S Main St"), if it has one.
    Single letters count only where they are compass points (not the Portuguese "e", "and")."""
    words = road.split()
    letters_ok = country in ("US", "CA", "AU", "GB")
    for i, w in enumerate(words):
        if w in FLIP and (len(w) > 2 or letters_ok):
            return " ".join([*words[:i], FLIP[w], *words[i + 1 :]])
    return None


HOUSE_NAMES = (
    "Rose Cottage", "Ivy Cottage", "The Old Rectory", "Manor Farm",
    "Orchard House", "The Laurels", "Mill House", "Holly Lodge",
)  # fmt: skip


def _house_pairs(r: Record, h: str) -> Iterator[Pair]:
    """GB homes known by name, not number (no eval record has one): a named house typed two
    ways (positive), another named house on the same street, and the bare street (negatives)."""
    c = r.components
    if r.country != "GB" or not c.get("house_number") or not c.get("road"):
        return
    k = int(_key(r.id)[:8], 16)
    name, other = HOUSE_NAMES[k % len(HOUSE_NAMES)], HOUSE_NAMES[(k + 1) % len(HOUSE_NAMES)]
    street = compose("GB", {x: v for x, v in c.items() if x not in ("house_number", "unit")})
    named = f"{name}, {street}"
    typed = f"{name}, {street}".lower().replace(",", "")
    yield Pair("GB", named, typed, True, "house_rewrite", h)
    yield Pair("GB", named, f"{other}, {street}", False, "house_name", h)
    yield Pair("GB", named, street, False, "house_dropped", h)


def _unit_number_pairs(r: Record, h: str) -> Iterator[Pair]:
    """AU "3/45" and CA "5-120" (unit and number in one): the same as "Unit 3, 45" (positive),
    not "345" (negative)."""
    c = r.components
    number, unit = c.get("house_number", ""), re.sub(r"\D", "", c.get("unit", ""))
    if r.country not in ("AU", "CA") or not number.isdigit() or not unit:
        return
    sep = "/" if r.country == "AU" else "-"
    bare = {k: v for k, v in c.items() if k != "unit"}
    joined = compose(r.country, {**bare, "house_number": f"{unit}{sep}{number}"})
    yield Pair(r.country, joined, r.input, True, "unit_number", h)
    run_on = compose(r.country, {**bare, "house_number": f"{unit}{number}"})
    yield Pair(r.country, joined, run_on, False, "run_on_number", h)


def _near_street(road: str, rng: random.Random) -> str | None:
    """Another street one letter away ("Hill St" → "Mill St"): the first letter of the longest
    name word changed. Real streets differ like this; a matcher cannot tell it from a typo."""
    words = road.split()
    longest = max(range(len(words)), key=lambda i: len(words[i]), default=-1)
    if longest < 0 or len(words[longest]) < 4 or not words[longest].isalpha():
        return None
    w = words[longest]
    first = rng.choice([ch for ch in "BCDFGHLMPRSTW" if ch != w[0].upper()])
    words[longest] = (first if w[0].isupper() else first.lower()) + w[1:]
    return " ".join(words)


def _spelled_ordinal(road: str) -> str | None:
    words = road.split()
    changed = [ORDINAL_WORDS.get(w.lower(), w) for w in words]
    return " ".join(changed) if changed != words else None


def pairs_for(records: list[Record], per_country: int, seed: int) -> Iterator[Pair]:
    """The pairs one country's eval records give, in a fixed order. Every address in a pair
    comes from records of the same half, so tuning on dev never sees a test address."""
    if not records:
        return
    cc = records[0].country
    picked = sorted(records, key=lambda r: _key(r.id))[:per_country]
    by_road: dict[str, list[Record]] = defaultdict(list)
    for r in records:
        by_road[r.components.get("road", "").lower()].append(r)
    same_half = {h: [r for r in picked if half(r.id) == h] for h in ("dev", "test")}
    for r in picked:
        rng = random.Random(f"{seed}:{r.id}")
        h = half(r.id)
        c = dict(r.components)
        donors = [d for d in same_half[h] if d.id != r.id]
        rewritten = _rewrite(r, rng)
        if rewritten != r.input:
            yield Pair(cc, r.input, rewritten, True, "rewrite", h)
        if cc == "US" and re.fullmatch(r"\d{5}", c.get("postcode", "")):
            zip4 = {**c, "postcode": f"{c['postcode']}-{rng.randint(1, 9999):04d}"}
            yield Pair(cc, r.input, _variant(r, zip4, rng), True, "zip4", h)
        spelled = _spelled_ordinal(c.get("road", ""))
        if spelled:
            yield Pair(cc, r.input, _variant(r, {**c, "road": spelled}, rng), True, "ordinal", h)
        number = c.get("house_number")
        moved = _moved_number(number, rng) if number else None
        if moved:
            yield Pair(
                cc, r.input, _variant(r, {**c, "house_number": moved}, rng), False, "number", h
            )
        if number and len(c) > 2:
            no_number = {k: v for k, v in c.items() if k != "house_number"}
            yield Pair(cc, r.input, _variant(r, no_number, rng), False, "number_dropped", h)
        yield from _house_pairs(r, h)
        near = _near_street(c.get("road", ""), rng)
        if near and number:
            yield Pair(cc, r.input, _variant(r, {**c, "road": near}, rng), False, "near_street", h)
        flipped = _flipped_direction(c.get("road", ""), cc)
        if flipped and number:
            turned = {**c, "road": flipped}
            yield Pair(cc, r.input, _variant(r, turned, rng), False, "direction", h)
        yield from _unit_number_pairs(r, h)
        if c.get("unit"):
            other = _other_unit(c["unit"])
            yield Pair(cc, r.input, _variant(r, {**c, "unit": other}, rng), False, "unit", h)
            dropped = {k: v for k, v in c.items() if k != "unit"}
            yield Pair(cc, r.input, _variant(r, dropped, rng), False, "unit_dropped", h)
        if not donors:
            continue
        donor = donors[int(_key(r.id)[:8], 16) % len(donors)]
        road = donor.components.get("road")
        if road and number and road.lower() != c.get("road", "").lower():
            yield Pair(cc, r.input, _variant(r, {**c, "road": road}, rng), False, "street", h)
        place_keys = ("city", "postcode", "state")
        place = {k: donor.components[k] for k in place_keys if k in donor.components}
        if number and place.get("city", "").lower() != c.get("city", "").lower():
            moved_place = {k: v for k, v in c.items() if k not in place_keys}
            yield Pair(cc, r.input, _variant(r, {**moved_place, **place}, rng), False, "place", h)
        neighbours = [
            n
            for n in by_road.get(c.get("road", "").lower(), [])
            if n.id != r.id
            and half(n.id) == h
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
