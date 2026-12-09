"""Eval records: schema, loading, and a content hash for result files."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

#: The libpostal labels the eval sets use.
LABELS: tuple[str, ...] = ("house_number", "road", "unit", "city", "state", "postcode")
#: Labels only some countries' records carry (a district in BR and IN); a set scores one of these
#: only when its records have it, so other sets' numbers do not change.
OPTIONAL_LABELS: tuple[str, ...] = ("suburb",)


def scored_labels(records: Iterable[Record]) -> tuple[str, ...]:
    """LABELS, plus each optional label that appears in any of ``records``."""
    present = {label for r in records for label in r.components}
    return LABELS + tuple(label for label in OPTIONAL_LABELS if label in present)


@dataclass(frozen=True)
class Record:
    """One address: the input string and its true components, keyed by libpostal label."""

    id: str
    country: str
    input: str
    components: dict[str, str]
    source: str
    licence: str

    def to_json(self) -> str:
        return json.dumps(
            {
                "id": self.id,
                "country": self.country,
                "input": self.input,
                "components": self.components,
                "source": self.source,
                "licence": self.licence,
            },
            ensure_ascii=False,
            sort_keys=False,
        )


def parse_record(line: str) -> Record:
    raw = json.loads(line)
    components = raw["components"]
    unknown = set(components) - set(LABELS) - set(OPTIONAL_LABELS)
    if unknown:
        raise ValueError(f"record {raw['id']}: unknown labels {sorted(unknown)}")
    return Record(
        id=str(raw["id"]),
        country=str(raw["country"]),
        input=str(raw["input"]),
        components={str(k): str(v) for k, v in components.items()},
        source=str(raw["source"]),
        licence=str(raw["licence"]),
    )


def load(path: Path) -> Iterator[Record]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield parse_record(line)


def write(path: Path, records: list[Record]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(record.to_json() + "\n")


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
