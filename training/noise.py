"""Realistic changes people make when typing an address.

Each change edits an ``Address`` in place and returns False when it does not apply. Changes act on
component values or on the layout, never on the rendered text, so the labels always follow the
text exactly. Street types come from F03's dictionaries (libpostal, MIT).
"""

from __future__ import annotations

import random
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from bench.build.messy import US_STATES
from bench.render import UNIT_WORDS
from training.layout import LAYOUTS, Address

ROOT = Path(__file__).resolve().parents[1]
DICTIONARIES = ROOT / "crates" / "postalite-core" / "data" / "dictionaries" / "en"

DIRECTIONALS = {
    "north": "n",
    "south": "s",
    "east": "e",
    "west": "w",
    "northeast": "ne",
    "northwest": "nw",
    "southeast": "se",
    "southwest": "sw",
}
STATE_NAMES = {abbr: name for abbr, name in US_STATES.items()}
STATE_ABBRS = {name.lower(): abbr for abbr, name in US_STATES.items()}
COUNTRY_NAMES = {
    "US": ("USA", "United States", "US", "United States of America"),
    "GB": ("UK", "United Kingdom", "Great Britain", "GB"),
    "CA": ("Canada", "CA", "CAN"),
    "AU": ("Australia", "AU", "AUS"),
    "DE": ("Deutschland", "Germany", "DE"),
    "FR": ("France", "FR"),
    "ES": ("España", "Spain", "ES", "Espana"),
    "IT": ("Italia", "Italy", "IT"),
    "BR": ("Brasil", "Brazil", "BR"),
    "IN": ("India", "IN", "Bharat"),
}
UNIT_FORMS = {
    "US": ("#{}", "Apt {}", "Apt. {}", "Unit {}", "Ste {}", "Suite {}", "Apartment {}"),
    "GB": ("Flat {}", "Apartment {}", "Unit {}"),
    "CA": ("Unit {}", "Apt {}", "Suite {}", "#{}"),
    "AU": ("Unit {}", "Flat {}", "Apartment {}", "U{}"),
    "BR": ("Apto {}", "Apt {}", "Sala {}"),
    "IN": ("Flat {}", "Flat No. {}"),
}
#: Province and state codes and names, so either spelling appears in training.
REGION_NAMES = {
    "CA": {
        "AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
        "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "ON": "Ontario",
        "PE": "Prince Edward Island", "QC": "Quebec", "SK": "Saskatchewan",
        "NT": "Northwest Territories", "NU": "Nunavut", "YT": "Yukon",
    },
    "AU": {
        "NSW": "New South Wales", "VIC": "Victoria", "QLD": "Queensland", "SA": "South Australia",
        "WA": "Western Australia", "TAS": "Tasmania", "NT": "Northern Territory",
        "ACT": "Australian Capital Territory",
    },
}  # fmt: skip
PO_BOX_FORMS = ("PO Box {}", "P.O. Box {}", "Po Box {}", "POB {}", "Post Office Box {}")
LOCALITY = ("city", "postcode", "state", "suburb")


@lru_cache(maxsize=1)
def street_forms() -> dict[str, tuple[str, ...]]:
    """Word → the forms of its street type: the full word and its common abbreviations."""
    forms: dict[str, tuple[str, ...]] = {}
    path = DICTIONARIES / "street_types.txt"
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        words = line.split("|")
        alternates = [w for w in words[1:5] if len(w) >= 2]
        group = tuple(w for w in [words[0], *alternates] if w.isalpha())
        if len(group) < 2:
            continue
        for word in group:
            forms.setdefault(word, group)
    return forms


def styled(word: str, like: str) -> str:
    """``word`` in the casing of ``like``."""
    if like.isupper() and len(like) > 1:
        return word.upper()
    if like[:1].isupper():
        return word.capitalize()
    return word.lower()


def _swap_word(c: dict[str, str], label: str, index: int, word: str) -> None:
    words = c[label].split()
    words[index] = word
    c[label] = " ".join(words)


def street_type(a: Address, rng: random.Random) -> bool:
    words = a.comps.get("road", "").split()
    forms = street_forms()
    for i in range(len(words) - 1, 0, -1):
        key = words[i].lower().rstrip(".")
        if key in forms:
            choice = rng.choice([f for f in forms[key] if f != key])
            new = styled(choice, words[i])
            if choice != forms[key][0] and rng.random() < 0.15:
                new += "."
            _swap_word(a.comps, "road", i, new)
            return True
    return False


def directional(a: Address, rng: random.Random) -> bool:
    words = a.comps.get("road", "").split()
    if len(words) < 2:
        return False
    abbrs = {v: k for k, v in DIRECTIONALS.items()}
    for i in (0, len(words) - 1):
        key = words[i].lower().rstrip(".")
        if key in DIRECTIONALS:
            new = DIRECTIONALS[key].upper()
        elif key in abbrs:
            new = styled(abbrs[key], words[i] if len(words[i]) > 1 else "Aa")
        else:
            continue
        _swap_word(a.comps, "road", i, new)
        return True
    return False


def casing(a: Address, rng: random.Random) -> bool:
    change = str.lower if rng.random() < 0.6 else str.upper
    a.comps = {k: change(v) for k, v in a.comps.items()}
    return True


def drop_part(a: Address, rng: random.Random) -> bool:
    present = [k for k in LOCALITY if k in a.comps]
    options = present if len(present) >= 2 else []
    if "house" in a.comps and "house_number" in a.comps:
        options.append("house")
    if not options:
        return False
    del a.comps[rng.choice(options)]
    return True


def typo(a: Address, rng: random.Random) -> bool:
    spots = [
        (label, i)
        for label in ("road", "city")
        for i, w in enumerate(a.comps.get(label, "").split())
        if len(w) >= 5 and w.isalpha()
    ]
    if not spots:
        return False
    label, i = rng.choice(spots)
    w = a.comps[label].split()[i]
    j = rng.randrange(1, len(w) - 2)
    kind = rng.choice(("swap", "drop", "double"))
    if kind == "swap":
        if w[j] == w[j + 1]:
            return False
        new = w[:j] + w[j + 1] + w[j] + w[j + 2 :]
    elif kind == "drop":
        new = w[:j] + w[j + 1 :]
    else:
        new = w[: j + 1] + w[j] + w[j + 1 :]
    _swap_word(a.comps, label, i, new)
    return True


def unit_format(a: Address, rng: random.Random) -> bool:
    unit = a.comps.get("unit", "")
    words = unit.replace("#", "# ").split()
    if words and (words[0] == "#" or words[0].lower().rstrip(".") in UNIT_WORDS):
        words = words[1:]
    if len(words) != 1:  # only "<designator> <value>" or a bare value is rewritten
        return False
    value = words[0]
    forms = [f.format(value) for f in UNIT_FORMS[a.country]]
    forms = [f for f in forms if f != unit]
    a.comps["unit"] = rng.choice(forms)
    return True


def state_name(a: Address, rng: random.Random) -> bool:
    state = a.comps.get("state", "")
    names = REGION_NAMES.get(a.country, STATE_NAMES)
    abbrs = {name.lower(): code for code, name in names.items()}
    if state.upper() in names:
        a.comps["state"] = names[state.upper()]
    elif state.lower() in abbrs:
        a.comps["state"] = abbrs[state.lower()]
    else:
        return False
    return True


def no_commas(a: Address, rng: random.Random) -> bool:
    a.commas = False
    return True


def layout(a: Address, rng: random.Random) -> bool:
    options = [name for name in LAYOUTS[a.country] if name != a.layout]
    if a.country in ("US", "CA") and "unit" not in a.comps:
        options = []
    if a.country == "GB" and "unit" not in a.comps and "house" not in a.comps:
        options = [o for o in options if o != "unit_inline"]
    if not options:
        return False
    a.layout = rng.choice(options)
    return True


def country(a: Address, rng: random.Random) -> bool:
    a.comps["country"] = rng.choice(COUNTRY_NAMES[a.country])
    return True


def po_box(a: Address, rng: random.Random) -> bool:
    if "road" not in a.comps:
        return False
    for label in ("house_number", "road", "unit", "house"):
        a.comps.pop(label, None)
    a.comps["po_box"] = rng.choice(PO_BOX_FORMS).format(rng.randint(1, 99_999))
    return True


STREET_PART = ("house", "house_number", "road", "unit", "po_box")


def street_only(a: Address, rng: random.Random) -> bool:
    """Just the street line ("12 Main St, Apt 4"), as typed into an address-line field."""
    if not any(label in a.comps for label in ("road", "po_box")):
        return False
    a.comps = {k: v for k, v in a.comps.items() if k in STREET_PART}
    return True


def locality_only(a: Address, rng: random.Random) -> bool:
    """Just the town part ("Springfield, IL 62704")."""
    if "city" not in a.comps:
        return False
    a.comps = {k: v for k, v in a.comps.items() if k not in STREET_PART}
    return True


Change = Callable[[Address, random.Random], bool]

#: Partial addresses, drawn before the other changes: (change, share of examples).
PARTIAL: dict[str, tuple[Change, float]] = {
    "street_only": (street_only, 0.05),
    "locality_only": (locality_only, 0.03),
}

CHANGES: dict[str, dict[str, Change]] = {
    "US": {
        "street_type": street_type,
        "directional": directional,
        "drop_part": drop_part,
        "typo": typo,
        "unit": unit_format,
        "state": state_name,
        "no_commas": no_commas,
        "layout": layout,
        "country": country,
        "po_box": po_box,
        "casing": casing,
    },
    "GB": {
        "street_type": street_type,
        "directional": directional,
        "drop_part": drop_part,
        "typo": typo,
        "unit": unit_format,
        "no_commas": no_commas,
        "layout": layout,
        "country": country,
        "casing": casing,
    },
}

_COMMON: dict[str, Change] = {
    "drop_part": drop_part,
    "typo": typo,
    "no_commas": no_commas,
    "layout": layout,
    "country": country,
    "casing": casing,
}
for _cc in ("CA", "AU"):
    CHANGES[_cc] = {
        "street_type": street_type,
        "directional": directional,
        "unit": unit_format,
        "state": state_name,
        **_COMMON,
    }
for _cc in ("DE", "FR", "ES", "IT", "BR", "IN"):
    CHANGES[_cc] = dict(_COMMON)
    if _cc in UNIT_FORMS:
        CHANGES[_cc] = {"unit": unit_format, **_COMMON}

#: How many changes an example gets: about a third stay clean, as most typed addresses are.
COUNT_WEIGHTS = (35, 35, 20, 10)


def apply_noise(a: Address, rng: random.Random) -> None:
    """Maybe cuts the address to a part, then draws 0 to 3 changes and applies them in the
    table's order (casing last)."""
    draw = rng.random()
    for name, (change, share) in PARTIAL.items():
        if draw < share:
            if change(a, rng):
                a.noise.append(name)
            break
        draw -= share
    k = rng.choices(range(len(COUNT_WEIGHTS)), weights=COUNT_WEIGHTS)[0]
    names = list(CHANGES[a.country])
    chosen = set(rng.sample(names, k))
    for name in names:
        if name in chosen and CHANGES[a.country][name](a, rng):
            a.noise.append(name)
