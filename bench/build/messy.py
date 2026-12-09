"""Build the messy sets: realistic typed variants of eval records.

Each messy record takes one eval record and applies one to three changes people make when
typing: lower case, no commas, a street type abbreviated or spelled out, a typo in the street name,
a missing city or postcode, a different unit format, a state spelled out. Labels follow the text as
typed, and every record must pass ``check_render`` (T5).

    python -m bench.build.messy --country us --count 200
"""

from __future__ import annotations

import argparse
import hashlib
import random
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from bench.evalset import Record, load, write
from bench.render import check_render, compose

ROOT = Path(__file__).resolve().parents[2]
SEED = 20261208

STREET_TYPES = {
    "Street": "St",
    "Road": "Rd",
    "Avenue": "Ave",
    "Drive": "Dr",
    "Lane": "Ln",
    "Court": "Ct",
    "Boulevard": "Blvd",
    "Place": "Pl",
    "Circle": "Cir",
    "Terrace": "Ter",
    "Crescent": "Cres",
    "Close": "Cl",
    "Gardens": "Gdns",
    "Parkway": "Pkwy",
    "Highway": "Hwy",
    "Trail": "Trl",
}
SPELLED = {abbr.lower(): full for full, abbr in STREET_TYPES.items()}

US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "DC": "District of Columbia",
    "FL": "Florida", "GA": "Georgia", "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois",
    "IN": "Indiana", "IA": "Iowa", "KS": "Kansas", "KY": "Kentucky", "LA": "Louisiana",
    "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts", "MI": "Michigan", "MN": "Minnesota",
    "MS": "Mississippi", "MO": "Missouri", "MT": "Montana", "NE": "Nebraska", "NV": "Nevada",
    "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico", "NY": "New York",
    "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma", "OR": "Oregon",
    "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina", "SD": "South Dakota",
    "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont", "VA": "Virginia",
    "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "PR": "Puerto Rico",
}  # fmt: skip

Comps = dict[str, str]
Change = Callable[
    [Comps, random.Random], bool
]  # edits comps in place; False when it does not apply


def street_type(c: Comps, rng: random.Random) -> bool:
    words = c.get("road", "").split()
    if len(words) < 2:
        return False
    last = words[-1]
    if last in STREET_TYPES:
        words[-1] = STREET_TYPES[last]
    elif last.lower().rstrip(".") in SPELLED:
        words[-1] = SPELLED[last.lower().rstrip(".")]
    else:
        return False
    c["road"] = " ".join(words)
    return True


def typo(c: Comps, rng: random.Random) -> bool:
    words = c.get("road", "").split()
    longest = max(range(len(words)), key=lambda i: len(words[i]), default=-1)
    if longest < 0 or len(words[longest]) < 5 or not words[longest].isalpha():
        return False
    w = words[longest]
    i = rng.randrange(1, len(w) - 2)
    if w[i] == w[i + 1]:
        return False
    words[longest] = w[:i] + w[i + 1] + w[i] + w[i + 2 :]
    c["road"] = " ".join(words)
    return True


def drop_part(c: Comps, rng: random.Random) -> bool:
    options = [k for k in ("city", "postcode") if k in c]
    if len(options) < 2:
        return False
    del c[rng.choice(options)]
    return True


def unit_format(c: Comps, rng: random.Random) -> bool:
    unit = c.get("unit", "")
    words = unit.replace("#", "# ").split()
    if len(words) != 2:
        return False
    choices = [f"#{words[1]}", f"Apt {words[1]}", f"Unit {words[1]}", f"Ste {words[1]}"]
    choices = [x for x in choices if x != unit]
    c["unit"] = rng.choice(choices)
    return True


def state_name(c: Comps, rng: random.Random) -> bool:
    full = US_STATES.get(c.get("state", ""))
    if full is None:
        return False
    c["state"] = full
    return True


CHANGES: dict[str, dict[str, Change]] = {
    "US": {
        "street_type": street_type,
        "typo": typo,
        "drop_part": drop_part,
        "unit": unit_format,
        "state": state_name,
    },
    "GB": {"street_type": street_type, "typo": typo, "drop_part": drop_part},
    "CA": {"street_type": street_type, "typo": typo, "drop_part": drop_part, "unit": unit_format},
    "AU": {"street_type": street_type, "typo": typo, "drop_part": drop_part, "unit": unit_format},
    **{c: {"typo": typo, "drop_part": drop_part} for c in ("DE", "FR", "ES", "IT", "BR", "IN")},
}
TEXT_CHANGES = ("lower", "no_commas")


def messy_record(record: Record, rng: random.Random) -> tuple[Record, list[str]] | None:
    comps = dict(record.components)
    names = list(CHANGES[record.country]) + list(TEXT_CHANGES)
    applied = []
    for name in rng.sample(names, rng.randint(1, 3)):
        if name in TEXT_CHANGES or CHANGES[record.country][name](comps, rng):
            applied.append(name)
    if not applied:
        return None
    text = compose(record.country, comps)
    if "no_commas" in applied:
        text = text.replace(",", "")
    if "lower" in applied:
        text = text.lower()
        comps = {k: v.lower() for k, v in comps.items()}
    out = Record(record.id, record.country, text, comps, record.source, record.licence)
    if check_render(text, comps):
        return None
    return out, applied


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--country", required=True, choices=[c.lower() for c in CHANGES])
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--seed", type=int, default=SEED)
    args = ap.parse_args()

    folder = ROOT / "bench" / "data" / args.country
    source = sorted(
        load(folder / "eval.jsonl"), key=lambda r: hashlib.sha256(r.id.encode()).hexdigest()
    )
    rng = random.Random(args.seed)
    out: list[Record] = []
    used: Counter[str] = Counter()
    for record in source:
        made = messy_record(record, rng)
        if made is None:
            continue
        out.append(made[0])
        used.update(made[1])
        if len(out) == args.count:
            break
    out.sort(key=lambda r: r.id)
    write(folder / "messy.jsonl", out)
    print(
        f"wrote {len(out)} messy {args.country.upper()} records; "
        f"changes: {dict(used.most_common())}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
