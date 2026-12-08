"""Turn true components into the address string a person would type, per country.

The component values are written into the string exactly, so every label can be found again in the
input (``check_render``). Field casing from government files is softened to
title case, because people rarely type capitals and the test should not hinge on it.
"""

from __future__ import annotations

import hashlib

from bench.metrics import light

UNIT_WORDS = {
    "apt",
    "apartment",
    "unit",
    "ste",
    "suite",
    "flat",
    "fl",
    "floor",
    "rm",
    "room",
    "bldg",
    "#",
}


def soften(text: str) -> str:
    """Title-case words written all in capitals (longer than two letters); leave the rest alone."""
    words = []
    for word in text.split():
        words.append(word.capitalize() if len(word) > 2 and word.isupper() else word)
    return " ".join(words)


def _pick(seed_text: str, options: tuple[str, ...]) -> str:
    n = int(hashlib.md5(seed_text.encode(), usedforsecurity=False).hexdigest()[:8], 16)
    return options[n % len(options)]


def unit_text(record_id: str, unit: str, country: str) -> str:
    """A bare unit ("5106", "A") gets a designator; one that has a word already keeps it."""
    unit = soften(unit.strip())
    if not unit:
        return ""
    first = unit.split()[0].lower().rstrip(".")
    if first in UNIT_WORDS or unit.startswith("#"):
        return unit
    designators = ("Apt", "Unit", "#") if country == "US" else ("Flat",)
    word = _pick(record_id + ":unit", designators)
    return f"#{unit}" if word == "#" else f"{word} {unit}"


def render(record_id: str, country: str, parts: dict[str, str]) -> tuple[str, dict[str, str]]:
    """Returns (input, components). ``parts`` holds raw values keyed by libpostal label."""
    c = {k: soften(v.strip()) for k, v in parts.items() if v and v.strip()}
    if "state" in c:
        c["state"] = c["state"].upper()
    if "postcode" in c:
        c["postcode"] = c["postcode"].upper()
    if "unit" in c:
        c["unit"] = unit_text(record_id, parts["unit"], country)
    return compose(country, c), c


def compose(country: str, c: dict[str, str]) -> str:
    """Join component values in the country's order; missing parts are left out."""
    street = " ".join(x for x in (c.get("house_number"), c.get("road")) if x)
    if country == "US":
        head = " ".join(x for x in (street, c.get("unit")) if x)
        tail = " ".join(x for x in (c.get("state"), c.get("postcode")) if x)
        return ", ".join(x for x in (head, c.get("city"), tail) if x)
    if country == "GB":
        return ", ".join(x for x in (c.get("unit"), street, c.get("city"), c.get("postcode")) if x)
    raise ValueError(f"no template for {country}")


def check_render(text: str, components: dict[str, str]) -> list[str]:
    """Problems that stop a record's labels from rendering back to its string (empty when fine).

    Every component must appear in the input as a run of whole tokens, the runs must not overlap,
    and together they must cover every token of the input.
    """
    tokens = light(text).split()
    used = [False] * len(tokens)
    problems = []
    for label, value in components.items():
        want = light(value).split()
        if not want:
            problems.append(f"{label} is empty")
            continue
        for start in range(len(tokens) - len(want) + 1):
            span = range(start, start + len(want))
            if tokens[start : start + len(want)] == want and not any(used[i] for i in span):
                for i in span:
                    used[i] = True
                break
        else:
            problems.append(f"{label} {value!r} not found in input")
    leftover = [t for t, u in zip(tokens, used, strict=True) if not u]
    if leftover:
        problems.append(f"unlabelled tokens {leftover}")
    return problems
