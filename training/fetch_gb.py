"""Fetch GB training records from OpenStreetMap (ODbL) via Geofabrik's Great Britain extract.

Downloads the extract (or takes one already downloaded), checks its md5 against Geofabrik's,
streams it once, keeps complete train-bucket addresses that are not held out, takes an even
sample by id hash, and deletes the extract. The records are a Derivative Database of OSM (ODbL).
Needs the bench venv (osmium). Run at low priority on the heavy-work machine.
"""

from __future__ import annotations

import hashlib
import heapq
import urllib.request
from pathlib import Path

from bench.render import render
from bench.split import bucket, usable_for_training
from training.cache import Base, write_base

URL = "https://download.geofabrik.de/europe/great-britain-latest.osm.pbf"
TYPES = {"n": "node", "w": "way", "r": "relation"}


def parts_from_tags(tags: dict[str, str]) -> dict[str, str] | None:
    """The components an OSM object gives, or None when the address is not complete.

    A house number or a house name, a street, a town and a postcode are required.
    """
    city = tags.get("addr:city") or tags.get("addr:town")
    number = tags.get("addr:housenumber", "")
    name = tags.get("addr:housename", "")
    if not ((number or name) and tags.get("addr:street") and city and tags.get("addr:postcode")):
        return None
    parts = {
        "house_number": number,
        "house": name,
        "road": tags["addr:street"],
        "suburb": tags.get("addr:suburb", ""),
        "city": city,
        "postcode": tags["addr:postcode"],
    }
    unit = tags.get("addr:unit", "")
    if unit and ";" not in unit and "-" not in unit:
        parts["unit"] = unit
    if ";" in number or (parts["suburb"] and parts["suburb"] == city):
        return None
    return {k: v for k, v in parts.items() if v.strip()}


def md5_of(path: Path) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def download(dest: Path, url: str = URL) -> Path:
    """Downloads the extract and its md5 file; raises if they disagree."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url + ".md5") as reply:  # noqa: S310 (fixed https URL)
        want = reply.read().decode().split()[0]
    with urllib.request.urlopen(url) as reply, dest.open("wb") as out:  # noqa: S310
        for block in iter(lambda: reply.read(1 << 20), b""):
            out.write(block)
    if md5_of(dest) != want:
        dest.unlink()
        raise SystemExit("GB extract failed its md5 check")
    return dest


def fetch(cache: Path, pbf: Path, count: int, held_out: frozenset[str]) -> int:
    """Writes ``count`` GB base records to the cache; returns how many were refused as held out."""
    import osmium  # type: ignore[import-not-found,unused-ignore]

    header = osmium.io.Reader(str(pbf), osmium.osm.osm_entity_bits.NOTHING)
    stamp = header.header().get("osmosis_replication_timestamp", "unknown")[:10]
    header.close()
    source = f"OpenStreetMap, Geofabrik great-britain extract {stamp}"

    limit = count + count // 20  # a margin for records the held-out check refuses
    heap: list[tuple[str, str, dict[str, str]]] = []  # max-heap on hash via inverted key
    processor = osmium.FileProcessor(str(pbf)).with_filter(osmium.filter.KeyFilter("addr:street"))
    for obj in processor:
        parts = parts_from_tags({t.k: t.v for t in obj.tags})
        if parts is None:
            continue
        rid = f"osm:{TYPES[obj.type_str()]}/{obj.id}"
        if bucket(rid) != "train":
            continue
        key = hashlib.sha256(rid.encode()).hexdigest()
        inverted = "".join(f"{15 - int(ch, 16):x}" for ch in key)
        if len(heap) < limit:
            heapq.heappush(heap, (inverted, rid, parts))
        elif inverted > heap[0][0]:
            heapq.heapreplace(heap, (inverted, rid, parts))

    kept: list[Base] = []
    refused = 0
    for _, rid, parts in sorted(heap, reverse=True):  # smallest hash first
        _, comps = render(rid, "GB", parts)
        if not usable_for_training(rid, comps, held_out):
            refused += 1
            continue
        kept.append(Base(rid, "GB", parts, source, "ODbL-1.0"))
        if len(kept) == count:
            break
    if len(kept) < count:
        raise SystemExit(f"only {len(kept)} GB records qualified; wanted {count}")
    write_base(
        cache,
        "GB",
        kept,
        {"source": source, "url": URL, "md5": md5_of(pbf), "refused_held_out": refused},
    )
    return refused
