"""Build the BR and IN eval sets (and, optionally, training records) from OpenStreetMap (ODbL).

Streams a Geofabrik country extract once. Complete addresses in the eval bucket (D-11) become the
eval set; with ``--train-cache``, an even sample of train-bucket addresses (minus any address held
out in an eval set) goes to F05's training cache. Both are Derivative Databases of OpenStreetMap
under the ODbL (bench/data/{br,in}/LICENSE.md).

    python -m bench.build.osm --country br --pbf brazil.osm.pbf --count 2000 \\
        --train-cache ~/postalite-work/cache/training --train-count 150000

Needs the bench venv (osmium). Run at low priority on the heavy-work machine; delete the PBF after.
"""

from __future__ import annotations

import argparse
import hashlib
import heapq
import re
from collections import Counter
from pathlib import Path

from bench.build.overture import sample
from bench.evalset import Record, write
from bench.render import TEMPLATES, check_render, render
from bench.split import bucket, held_out_keys, usable_for_training

ROOT = Path(__file__).resolve().parents[2]
TYPES = {"n": "node", "w": "way", "r": "relation"}


def parts_from_tags(country: str, tags: dict[str, str]) -> dict[str, str] | None:
    """The components an OSM object gives, or None when the address is not complete enough."""
    street = tags.get("addr:street", "")
    city = tags.get("addr:city", "")
    number = tags.get("addr:housenumber", "")
    code = re.sub(r"\s+", "", tags.get("addr:postcode", ""))
    if country == "BR":
        m = re.fullmatch(r"(\d{5})-?(\d{3})", code)
        if not (m and street and city and number):
            return None
        code = f"{m.group(1)}-{m.group(2)}"
    elif country == "IN":  # Indian addresses are often written without a PIN; a bad one is dropped
        if not (street and city):
            return None
        if not re.fullmatch(r"\d{6}", code):
            code = ""
    else:
        raise ValueError(f"no OSM rules for {country}")
    if ";" in number or city == street:
        return None
    # Free text in a tag (a shop name as the number, a whole address as the street) is not a
    # labelled address: numbers need a digit and stay short, and no part holds a comma.
    if number and not (re.search(r"\d", number) and len(number) <= 12):
        return None
    if any("," in v for v in (number, street, city, tags.get("addr:suburb", ""))):
        return None
    parts = {
        "house_number": number,
        "road": street,
        "suburb": tags.get("addr:suburb", ""),
        "city": city,
        "state": tags.get("addr:state", ""),
        "postcode": code,
    }
    if parts["suburb"] == city:
        parts["suburb"] = ""
    return {k: v.strip() for k, v in parts.items() if v and v.strip()}


def spread(records: list[Record], count: int) -> list[Record]:
    """``sample``, with no city more than a tenth of the set: bulk imports make a few cities
    (Fortaleza in Brazil) a large share of OpenStreetMap's complete addresses."""
    cap = max(1, count // 10)
    taken: Counter[str] = Counter()
    keep = []
    for r in sorted(records, key=lambda r: hashlib.sha256(r.id.encode()).hexdigest()):
        city = r.components.get("city", "")
        if taken[city] < cap:
            taken[city] += 1
            keep.append(r)
    return sample(keep, count)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--country", required=True, choices=["br", "in"])
    ap.add_argument("--pbf", type=Path, required=True)
    ap.add_argument("--count", type=int, default=2_000)
    ap.add_argument("--train-cache", type=Path)
    ap.add_argument("--train-count", type=int, default=150_000)
    args = ap.parse_args()
    country = args.country.upper()

    import osmium  # type: ignore[import-not-found,unused-ignore]

    header = osmium.io.Reader(str(args.pbf), osmium.osm.osm_entity_bits.NOTHING)
    stamp = header.header().get("osmosis_replication_timestamp", "unknown")[:10]
    header.close()
    name = {"BR": "brazil", "IN": "india"}[country]
    source = f"OpenStreetMap, Geofabrik {name} extract {stamp}"

    evals: list[Record] = []
    limit = args.train_count + args.train_count // 10
    heap: list[tuple[str, str, dict[str, str]]] = []  # the smallest id hashes, via inverted keys
    seen = 0
    processor = osmium.FileProcessor(str(args.pbf)).with_filter(
        osmium.filter.KeyFilter("addr:street")
    )
    for obj in processor:
        parts = parts_from_tags(country, {t.k: t.v for t in obj.tags})
        if parts is None:
            continue
        seen += 1
        rid = f"osm:{TYPES[obj.type_str()]}/{obj.id}"
        if bucket(rid) == "eval":
            keep = {k: v for k, v in parts.items() if any(k in c for c in TEMPLATES[country])}
            text, comps = render(rid, country, keep)
            if not check_render(text, comps):
                evals.append(Record(rid, country, text, comps, source, "ODbL-1.0"))
        elif args.train_cache:
            key = hashlib.sha256(rid.encode()).hexdigest()
            inverted = "".join(f"{15 - int(ch, 16):x}" for ch in key)
            if len(heap) < limit:
                heapq.heappush(heap, (inverted, rid, parts))
            elif inverted > heap[0][0]:
                heapq.heapreplace(heap, (inverted, rid, parts))

    evals = spread(evals, args.count)
    if len(evals) < args.count:
        raise SystemExit(f"only {len(evals)} {country} eval records qualified; wanted {args.count}")
    out = ROOT / "bench" / "data" / country.lower() / "eval.jsonl"
    write(out, evals)
    print(f"complete addresses seen: {seen}; wrote {len(evals)} to {out}")
    print("top cities:", Counter(r.components.get("city") for r in evals).most_common(10))

    if args.train_cache:
        from training.cache import Base, write_base

        held = held_out_keys(sorted((ROOT / "bench" / "data").glob("*/*.jsonl")))
        bases = [Base(rid, country, p, source, "ODbL-1.0") for _, rid, p in heap]
        usable = [
            b for b in bases if usable_for_training(b.id, render(b.id, country, b.parts)[1], held)
        ]
        kept = sample(usable, args.train_count)
        meta = {"source": source, "refused_held_out": len(bases) - len(usable), "seen": seen}
        write_base(args.train_cache, country, kept, meta)
        print(f"wrote {len(kept)} {country} training records to {args.train_cache}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
