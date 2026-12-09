"""Train / eval split by a stable hash of the source record id (decision D-11).

The same rule is used by the benchmark (F04) and by training (F05), so an eval record can never
be trained on.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Literal

Split = Literal["eval", "train"]

#: One record in EVAL_MODULUS is held out for evaluation.
EVAL_MODULUS = 100


def bucket_number(source_id: str) -> int:
    """The record's bucket in ``range(EVAL_MODULUS)``: md5 of the UTF-8 id, first 8 hex digits."""
    digest = hashlib.md5(source_id.encode("utf-8"), usedforsecurity=False).hexdigest()
    return int(digest[:8], 16) % EVAL_MODULUS


def bucket(source_id: str) -> Split:
    """``"eval"`` for bucket 0, ``"train"`` for every other bucket."""
    if not source_id:
        raise ValueError("source_id must not be empty")
    return "eval" if bucket_number(source_id) == 0 else "train"


#: The same rule in DuckDB SQL, for builders that filter rows before they reach Python.
#: ``{col}`` is the SQL expression that yields the source id.
SQL_EVAL_FILTER = "(('0x' || substr(md5({col}), 1, 8))::UBIGINT % " + str(EVAL_MODULUS) + ") = 0"


def address_key(components: Mapping[str, str]) -> str:
    """The address itself, independent of which source or id carries it.

    House number, street (canonicalized with postalite's normalizer, so "Main Street" and "Main St"
    agree), unit and postcode. Two records of the same address from different sources, or under
    different ids (an OSM building and the node inside it), share a key.
    """
    from postalite import expand_address

    street = " ".join(x for x in (components.get("house_number"), components.get("road")) if x)
    variants = expand_address(street) if street else [""]
    parts = [variants[0] if variants else street.lower()]
    for label in ("unit", "postcode"):
        words = "".join(c if c.isalnum() else " " for c in components.get(label, "").casefold())
        kept = words.split()
        if label == "unit":  # "Apt 5", "Unit 5" and "#5" are the same flat
            kept = [w for w in kept if w not in _UNIT_DESIGNATORS]
            parts.append(" ".join(kept))
            continue
        code = "".join(kept)  # "CB7 4AA" = "CB74AA"; a ZIP+4 is the same address as its ZIP
        parts.append(code[:5] if len(code) == 9 and code.isdigit() else code)
    return "|".join(parts)


_UNIT_DESIGNATORS = frozenset(
    {"apt", "apartment", "unit", "ste", "suite", "flat", "fl", "floor", "rm", "room", "bldg"}
)


def held_out_keys(paths: Iterable[Path]) -> frozenset[str]:
    """Address keys of every record in the given eval sets."""
    from bench.evalset import load

    return frozenset(address_key(r.components) for path in paths for r in load(path))


def usable_for_training(
    source_id: str, components: Mapping[str, str], held_out: frozenset[str]
) -> bool:
    """The rule training (F05) must apply: train bucket, and not an address that is held out.

    ``held_out`` comes from ``held_out_keys`` over every committed eval set.
    """
    return bucket(source_id) == "train" and address_key(components) not in held_out
