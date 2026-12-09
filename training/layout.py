"""Render an address as typed text with a label for every token.

An address is a set of component values (keyed by libpostal label), a layout and a comma flag. The
layout says which components go in which comma-separated clause and in what order. Rendering
returns the text and its tokens as ``[start, end, label]`` character spans: tokens are the
whitespace-separated pieces of each value with any commas at their edges left outside the span.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

#: Every label the training data uses (libpostal's names).
TRAIN_LABELS: tuple[str, ...] = (
    "house",
    "house_number",
    "road",
    "unit",
    "po_box",
    "suburb",
    "city",
    "state",
    "postcode",
    "country",
)

Clauses = tuple[tuple[str, ...], ...]

LAYOUTS: dict[str, dict[str, Clauses]] = {
    "US": {
        "standard": (
            ("po_box", "house_number", "road", "unit"),
            ("city",),
            ("state", "postcode"),
            ("country",),
        ),
        "unit_clause": (
            ("po_box", "house_number", "road"),
            ("unit",),
            ("city",),
            ("state", "postcode"),
            ("country",),
        ),
        "unit_first": (
            ("unit",),
            ("po_box", "house_number", "road"),
            ("city",),
            ("state", "postcode"),
            ("country",),
        ),
    },
    "GB": {
        "standard": (
            ("unit",),
            ("house",),
            ("po_box", "house_number", "road"),
            ("suburb",),
            ("city",),
            ("postcode",),
            ("country",),
        ),
        "city_postcode": (
            ("unit",),
            ("house",),
            ("po_box", "house_number", "road"),
            ("suburb",),
            ("city", "postcode"),
            ("country",),
        ),
        "unit_inline": (
            ("unit", "house", "po_box", "house_number", "road"),
            ("suburb",),
            ("city",),
            ("postcode",),
            ("country",),
        ),
    },
}

LAYOUTS["CA"] = LAYOUTS["US"]
LAYOUTS["AU"] = {
    "standard": (
        ("unit",),
        ("house",),
        ("po_box", "house_number", "road"),
        ("suburb",),
        ("city", "state", "postcode"),
        ("country",),
    ),
    "unit_inline": (
        ("unit", "po_box", "house_number", "road"),
        ("city", "state", "postcode"),
        ("country",),
    ),
    "split": (
        ("unit",),
        ("house_number", "road"),
        ("city",),
        ("state", "postcode"),
        ("country",),
    ),
}
_POSTCODE_CITY = {
    "DE": ("road", "house_number"),
    "FR": ("house_number", "road"),
    "ES": ("road", "house_number"),
    "IT": ("road", "house_number"),
}
for _cc, _street in _POSTCODE_CITY.items():
    LAYOUTS[_cc] = {
        "standard": (
            ("house",),
            ("po_box", *_street, "unit"),
            ("suburb",),
            ("postcode", "city", "state"),
            ("country",),
        ),
        "split": (("house",), (*_street, "unit"), ("postcode",), ("city",), ("country",)),
    }
LAYOUTS["BR"] = {
    "standard": (
        ("road",),
        ("house_number", "unit"),
        ("suburb",),
        ("city", "state"),
        ("postcode",),
        ("country",),
    ),
    "road_number": (
        ("po_box", "road", "house_number", "unit"),
        ("suburb",),
        ("city", "state"),
        ("postcode",),
        ("country",),
    ),
}
LAYOUTS["IN"] = {
    "standard": (
        ("unit",), ("house",), ("house_number",), ("road",), ("suburb",), ("city",),
        ("state", "postcode"), ("country",),
    ),
    "number_road": (
        ("unit", "house", "house_number", "road"), ("suburb",), ("city", "postcode"),
        ("state",), ("country",),
    ),
}  # fmt: skip

Token = list[Any]  # [start, end, label]; a list so it round-trips through JSON unchanged

_WORD = re.compile(r"\S+")


@dataclass
class Address:
    country: str
    comps: dict[str, str]
    layout: str = "standard"
    commas: bool = True
    noise: list[str] = field(default_factory=list)


def clean(value: str) -> str:
    """One space between words, no commas or spaces at the edges."""
    return " ".join(value.split()).strip(" ,")


def word_spans(value: str, offset: int, label: str) -> list[Token]:
    spans: list[Token] = []
    for m in _WORD.finditer(value):
        start, end = m.start(), m.end()
        while start < end and value[start] == ",":
            start += 1
        while end > start and value[end - 1] == ",":
            end -= 1
        if start < end:
            spans.append([offset + start, offset + end, label])
    return spans


def realize(addr: Address) -> tuple[str, list[Token]]:
    """The typed text and its labelled tokens."""
    unknown = set(addr.comps) - set(TRAIN_LABELS)
    if unknown:
        raise ValueError(f"unknown labels {sorted(unknown)}")
    text = ""
    tokens: list[Token] = []
    for clause in LAYOUTS[addr.country][addr.layout]:
        values = [(label, clean(addr.comps.get(label, ""))) for label in clause]
        values = [(label, v) for label, v in values if v]
        if not values:
            continue
        if text:
            text += ", " if addr.commas else " "
        for j, (label, value) in enumerate(values):
            if j:
                text += " "
            tokens.extend(word_spans(value, len(text), label))
            text += value
    return text, tokens


def span_problems(text: str, tokens: list[Token]) -> list[str]:
    """Why the tokens do not label the text exactly (empty when they do).

    Tokens must be in order, inside the text, free of spaces and edge commas, and together cover
    every character that is not a space or a comma.
    """
    problems: list[str] = []
    covered = [False] * len(text)
    last_end = 0
    for start, end, label in tokens:
        if label not in TRAIN_LABELS:
            problems.append(f"unknown label {label}")
        if not (last_end <= start < end <= len(text)):
            problems.append(f"bad span {start}-{end}")
            continue
        piece = text[start:end]
        if any(ch.isspace() for ch in piece) or piece[0] == "," or piece[-1] == ",":
            problems.append(f"token {piece!r} has spaces or edge commas")
        for i in range(start, end):
            covered[i] = True
        last_end = end
    loose = [ch for ch, c in zip(text, covered) if not c and not ch.isspace() and ch != ","]
    if loose:
        problems.append(f"unlabelled characters {''.join(loose)!r}")
    return problems


def components(text: str, tokens: list[Token]) -> dict[str, str]:
    """Group token text by label, joined with spaces: what a parser should return."""
    out: dict[str, list[str]] = {}
    for start, end, label in tokens:
        out.setdefault(label, []).append(text[start:end])
    return {label: " ".join(words) for label, words in out.items()}
