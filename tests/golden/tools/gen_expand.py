"""Generate tests/golden/expand_address_generated.jsonl (seeded, reproducible).

Each case is an address built from parts, with some parts written as abbreviations. The expected
first variant is the address with every part in its full form, taken from the dictionaries. Only
abbreviations with exactly one meaning (and not marked ambiguous) are used, and no case contains a
multi-word dictionary phrase, so the expectation never depends on the ranking rules under test.

Run from the repo root:  python3 tests/golden/tools/gen_expand.py
"""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DICT = ROOT / "crates" / "postalite-core" / "data" / "dictionaries" / "en"
OUT = ROOT / "tests" / "golden" / "expand_address_generated.jsonl"
SEED = 20261208
FILES = [
    "street_types",
    "level_types_numbered",
    "level_types_standalone",
    "unit_types_numbered",
    "unit_types_standalone",
    "post_office",
    "building_types",
    "directionals",
    "personal_titles",
    "toponyms",
    "synonyms",
    "qualifiers",
]


def clean_entry(s: str) -> str:
    s = s.lower().replace(".", "").replace("'", "")
    return " ".join(re.sub(r"[^\w&-]+", " ", s).split())


def load() -> tuple[dict[str, set[str]], set[str], set[str], dict[str, list[list[str]]]]:
    meanings: dict[str, set[str]] = {}
    canonicals: set[str] = set()
    by_file: dict[str, list[list[str]]] = {}
    for name in FILES:
        rows = []
        for line in (DICT / f"{name}.txt").read_text(encoding="utf-8").splitlines():
            if line.startswith("#") or not line.strip():
                continue
            fields = [f for f in (clean_entry(x) for x in line.split("|")) if f]
            if not fields:
                continue
            canonicals.add(fields[0])
            for f in fields:
                meanings.setdefault(f, set()).add(fields[0])
            rows.append(fields)
        by_file[name] = rows
    amb_lines = (DICT / "ambiguous_expansions.txt").read_text(encoding="utf-8").splitlines()
    ambiguous = {clean_entry(x) for x in amb_lines if x and not x.startswith("#")}
    return meanings, canonicals, ambiguous, by_file


MEANINGS, CANON, AMBIG, BY_FILE = load()
PHRASE_TOKENS = {t for p in MEANINGS for t in p.split(" ")}


def unique_aliases(file: str, canonical: str) -> list[str]:
    for row in BY_FILE[file]:
        if row[0] == canonical:
            return [
                a
                for a in row[1:]
                if a.isalpha()
                and len(a) >= 2
                and a not in AMBIG
                and a not in CANON
                and MEANINGS.get(a) == {canonical}
            ]
    return []


def plain(words: list[str]) -> list[str]:
    """Words that are in no dictionary phrase at all."""
    return [w for w in words if w.lower() not in PHRASE_TOKENS]


US_NAMES = plain(
    [
        "main",
        "oak",
        "maple",
        "cedar",
        "pine",
        "elm",
        "lincoln",
        "jefferson",
        "franklin",
        "jackson",
        "walnut",
        "chestnut",
        "spruce",
        "willow",
        "sunset",
        "highland",
        "meadow",
        "church",
        "spring",
        "union",
        "liberty",
        "market",
        "water",
        "cherry",
        "hickory",
        "magnolia",
        "dogwood",
        "birch",
        "laurel",
        "sycamore",
        "poplar",
        "aspen",
        "juniper",
    ]
)
US_CITIES = plain(
    [
        "springfield",
        "portland",
        "austin",
        "denver",
        "columbus",
        "madison",
        "salem",
        "dayton",
        "tulsa",
        "fresno",
        "boise",
        "reno",
        "omaha",
        "tacoma",
        "toledo",
        "akron",
        "raleigh",
        "lansing",
        "topeka",
        "wichita",
        "spokane",
        "eugene",
        "provo",
        "orlando",
        "tampa",
        "atlanta",
        "boston",
        "seattle",
    ]
)
US_STATES = [
    s
    for s in [
        "illinois",
        "oregon",
        "texas",
        "ohio",
        "colorado",
        "florida",
        "georgia",
        "nevada",
        "utah",
        "arizona",
    ]
    if s in CANON
]
US_TYPES = [
    t
    for t in [
        "street",
        "avenue",
        "road",
        "boulevard",
        "drive",
        "lane",
        "court",
        "place",
        "terrace",
        "parkway",
        "highway",
        "circle",
        "trail",
        "way",
    ]
    if t in CANON
]
GB_NAMES = plain(
    [
        "high",
        "church",
        "station",
        "victoria",
        "queen",
        "albert",
        "manor",
        "school",
        "grange",
        "windsor",
        "richmond",
        "chapel",
        "orchard",
        "nelson",
        "wellington",
        "cromwell",
        "clarence",
    ]
)
GB_TOWNS = plain(
    [
        "oxford",
        "cambridge",
        "leeds",
        "bristol",
        "exeter",
        "derby",
        "leicester",
        "norwich",
        "reading",
        "brighton",
        "durham",
        "chester",
        "preston",
        "sheffield",
        "glasgow",
        "edinburgh",
        "cardiff",
        "swansea",
    ]
)
GB_LOCAL = plain(
    ["headington", "jericho", "clifton", "chapeltown", "heaton", "fulwood", "roath", "morningside"]
)
GB_TYPES = [
    t
    for t in [
        "street",
        "road",
        "lane",
        "close",
        "crescent",
        "avenue",
        "drive",
        "gardens",
        "grove",
        "place",
        "way",
        "terrace",
        "mews",
        "square",
        "row",
        "walk",
        "parade",
    ]
    if t in CANON
]
GB_AREAS = [
    "OX",
    "CB",
    "LS",
    "BS",
    "EX",
    "DE",
    "LE",
    "NR",
    "RG",
    "BN",
    "DH",
    "CH",
    "PR",
    "S",
    "G",
    "EH",
    "CF",
    "SA",
]
INWARD = "ABDEFGHJLNPQRSTUWXYZ"


def written(rng: random.Random, file: str, canonical: str) -> tuple[str, str]:
    """(as typed, full form): the full form or one of its unique abbreviations, any case."""
    aliases = unique_aliases(file, canonical)
    typed = (
        rng.choice(aliases) + rng.choice(["", "."]) if aliases and rng.random() < 0.7 else canonical
    )
    case = rng.choice([str.title, str.upper, str.lower, str.title])
    return case(typed), canonical


def us_case(rng: random.Random) -> tuple[str, str]:
    parts: list[tuple[str, str]] = [(str(rng.randint(1, 9999)), "")]
    if rng.random() < 0.3:
        parts.append(written(rng, "directionals", rng.choice(["north", "south", "east", "west"])))
    name = rng.choice(US_NAMES)
    parts.append((name.title(), name))
    parts.append(written(rng, "street_types", rng.choice(US_TYPES)))
    if rng.random() < 0.3:
        typed, full = written(
            rng, "unit_types_numbered", rng.choice(["apartment", "suite", "unit"])
        )
        num = str(rng.randint(1, 999)) + rng.choice(["", "", "a", "b"])
        parts.append((f"{typed} {num}", f"{full} {num}"))
    typed_street = " ".join(p[0] for p in parts)
    full_street = " ".join(p[1] or p[0] for p in parts)
    city = rng.choice(US_CITIES)
    zip_code = f"{rng.randint(10000, 99999)}"
    state = rng.choice(US_STATES + [""])
    tail_typed = f"{city.title()}, {state.title() + ' ' if state else ''}{zip_code}"
    tail_full = f"{city} {state + ' ' if state else ''}{zip_code}"
    return f"{typed_street}, {tail_typed}", f"{full_street} {tail_full}".lower()


def gb_case(rng: random.Random) -> tuple[str, str]:
    typed, full = [], []
    if rng.random() < 0.35:
        unit_typed, unit_full = written(rng, "unit_types_numbered", "flat")
        n = str(rng.randint(1, 40))
        typed.append(f"{unit_typed} {n},")
        full.append(f"{unit_full} {n}")
    n = str(rng.randint(1, 250))
    name = rng.choice(GB_NAMES)
    t_typed, t_full = written(rng, "street_types", rng.choice(GB_TYPES))
    typed.append(f"{n} {name.title()} {t_typed},")
    full.append(f"{n} {name} {t_full}")
    if rng.random() < 0.4:
        loc = rng.choice(GB_LOCAL)
        typed.append(f"{loc.title()},")
        full.append(loc)
    town = rng.choice(GB_TOWNS)
    outward = f"{rng.choice(GB_AREAS)}{rng.randint(1, 20)}"
    pc = f"{outward} {rng.randint(0, 9)}{rng.choice(INWARD)}{rng.choice(INWARD)}"
    typed.append(f"{town.title()} {pc}")
    full.append(f"{town} {pc.lower()}")
    return " ".join(typed), " ".join(full)


def safe(full: str) -> bool:
    """No multi-word phrase inside, and every token is plain, a full form, or a number."""
    tokens = full.split(" ")
    for size in range(2, 6):
        for i in range(len(tokens) - size + 1):
            if " ".join(tokens[i : i + size]) in MEANINGS:
                return False
    return all(t not in MEANINGS or t in CANON for t in tokens)


def main() -> None:
    rng = random.Random(SEED)
    rows, seen = [], set()
    for country, make, count in (("us", us_case, 220), ("gb", gb_case, 110)):
        made = 0
        while made < count:
            typed, full = make(rng)
            if typed in seen or not safe(full):
                continue
            seen.add(typed)
            rows.append(
                {
                    "fn": "expand_address",
                    "country": country,
                    "input": typed,
                    "expected": {"first": full, "contains": []},
                }
            )
            made += 1
    OUT.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    print(f"wrote {len(rows)} cases to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
