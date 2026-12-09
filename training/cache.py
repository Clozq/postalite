"""The training cache: base records fetched once, examples built from them, and a manifest.

The cache lives outside git (``POSTALITE_TRAIN_CACHE``, default ``~/.cache/postalite-training``).
Files are gzip JSON lines written with a fixed header, so the same rows give the same bytes; the
manifest records the sha256 of each file's uncompressed contents, which does not depend on zlib.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MANIFEST = "manifest.json"


def default_cache() -> Path:
    return Path(os.environ.get("POSTALITE_TRAIN_CACHE", "~/.cache/postalite-training")).expanduser()


@dataclass(frozen=True)
class Base:
    """One fetched address: raw component values keyed by libpostal label, before rendering."""

    id: str
    country: str
    parts: dict[str, str]
    source: str
    licence: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "country": self.country,
            "parts": self.parts,
            "source": self.source,
            "licence": self.licence,
        }

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> Base:
        return cls(
            id=str(raw["id"]),
            country=str(raw["country"]),
            parts={str(k): str(v) for k, v in raw["parts"].items()},
            source=str(raw["source"]),
            licence=str(raw["licence"]),
        )


def dumps(row: Mapping[str, Any]) -> str:
    return json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def write_jsonl_gz(path: Path, rows: Iterable[Mapping[str, Any]]) -> tuple[str, int]:
    """Writes rows atomically; returns (sha256 of the uncompressed bytes, row count)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    digest = hashlib.sha256()
    count = 0
    with tmp.open("wb") as raw:
        handle = gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0, compresslevel=6)
        with handle:
            for row in rows:
                line = (dumps(row) + "\n").encode("utf-8")
                digest.update(line)
                handle.write(line)
                count += 1
    tmp.replace(path)
    return digest.hexdigest(), count


def read_jsonl_gz(path: Path) -> Iterator[dict[str, Any]]:
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def content_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with gzip.open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def read_manifest(cache: Path) -> dict[str, Any]:
    path = cache / MANIFEST
    return dict(json.loads(path.read_text(encoding="utf-8"))) if path.exists() else {}


def update_manifest(cache: Path, key: str, value: Any) -> None:
    manifest = read_manifest(cache)
    manifest[key] = value
    cache.mkdir(parents=True, exist_ok=True)
    tmp = cache / (MANIFEST + ".tmp")
    tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(cache / MANIFEST)


def base_path(cache: Path, country: str) -> Path:
    return cache / "base" / f"{country.lower()}.jsonl.gz"


def read_base(cache: Path, country: str) -> Iterator[Base]:
    for raw in read_jsonl_gz(base_path(cache, country)):
        yield Base.from_dict(raw)


def write_base(cache: Path, country: str, records: list[Base], source: Mapping[str, Any]) -> None:
    """Writes one country's base records, sorted by id, and records them in the manifest."""
    records = sorted(records, key=lambda r: r.id)
    sha, count = write_jsonl_gz(base_path(cache, country), (r.to_dict() for r in records))
    update_manifest(cache, f"base_{country.lower()}", {**source, "rows": count, "sha256": sha})
