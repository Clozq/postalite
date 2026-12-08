"""Build the GB eval set from OpenStreetMap (ODbL), using Geofabrik's Great Britain extract.

Streams the extract once, keeps objects tagged with a house number, street, town and postcode whose
id falls in the eval bucket (D-11), and writes a spread of them. The output is a Derivative Database
of OpenStreetMap and carries the ODbL (see bench/data/gb/LICENSE.md).

    python -m bench.build.gb_osm --pbf great-britain-latest.osm.pbf --count 5000

Needs the bench venv (osmium). Run at low priority on the heavy-work machine, then delete the PBF.
"""

from __future__ import annotations

import argparse
import hashlib
from collections import Counter
from pathlib import Path

from bench.evalset import Record, write
from bench.render import check_render, render
from bench.split import bucket

ROOT = Path(__file__).resolve().parents[2]
TYPES = {"n": "node", "w": "way", "r": "relation"}


def parts_from_tags(tags: dict[str, str]) -> dict[str, str] | None:
    """The components an OSM object gives, or None when the address is not complete."""
    city = tags.get("addr:city") or tags.get("addr:town")
    need = (tags.get("addr:housenumber"), tags.get("addr:street"), city, tags.get("addr:postcode"))
    if not all(need):
        return None
    parts = {
        "house_number": tags["addr:housenumber"],
        "road": tags["addr:street"],
        "city": city or "",
        "postcode": tags["addr:postcode"],
    }
    unit = tags.get("addr:unit", "")
    if unit and ";" not in unit and "-" not in unit:
        parts["unit"] = unit
    return parts


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--pbf", type=Path, required=True)
    ap.add_argument("--count", type=int, default=5_000)
    ap.add_argument("--out", type=Path, default=ROOT / "bench" / "data" / "gb" / "eval.jsonl")
    args = ap.parse_args()

    import osmium  # type: ignore[import-not-found,unused-ignore]

    header = osmium.io.Reader(str(args.pbf), osmium.osm.osm_entity_bits.NOTHING)
    stamp = header.header().get("osmosis_replication_timestamp", "unknown")[:10]
    header.close()
    source = f"OpenStreetMap, Geofabrik great-britain extract {stamp}"

    seen = 0
    records: list[Record] = []
    processor = osmium.FileProcessor(str(args.pbf)).with_filter(
        osmium.filter.KeyFilter("addr:housenumber")
    )
    for obj in processor:
        tags = {t.k: t.v for t in obj.tags}
        parts = parts_from_tags(tags)
        if parts is None:
            continue
        seen += 1
        rid = f"osm:{TYPES[obj.type_str()]}/{obj.id}"
        if bucket(rid) != "eval":
            continue
        text, comps = render(rid, "GB", parts)
        if not check_render(text, comps):
            records.append(Record(rid, "GB", text, comps, source, "ODbL-1.0"))

    records = sorted(records, key=lambda r: hashlib.sha256(r.id.encode()).hexdigest())[: args.count]
    records.sort(key=lambda r: r.id)
    if len(records) < args.count:
        raise SystemExit(f"only {len(records)} records qualified; wanted {args.count}")
    write(args.out, records)
    towns = Counter(r.components["city"] for r in records)
    print(f"complete addresses seen: {seen}; wrote {len(records)} to {args.out}")
    print(
        "with unit:",
        sum("unit" in r.components for r in records),
        "top towns:",
        towns.most_common(15),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
