"""Build the OpenCage-layout eval sets: each country's held-out records, in OpenCage's templates.

The clean and messy sets are written by ``bench/render.py``, in the same layouts postalite's
training data uses. These sets use a formatter we did not write (the one libpostal's training data
was rendered with), from the same held-out records: no new data source and nothing from the
training bucket. They are not an independent test: for the ten launch countries OpenCage's layouts
mostly match postalite's own, and the report measures by how much (``bench/report.py``). A label
is kept only if the template wrote it into the text; a record whose text no longer covers its
labels cleanly is skipped and counted.

    python -m bench.opencage_sets        # rewrites bench/data/<cc>/opencage.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
from collections.abc import Sequence
from pathlib import Path

from bench.evalset import Record, load, write
from bench.metrics import light
from bench.opencage import render
from bench.render import check_render

DATA = Path(__file__).resolve().parent / "data"
PER_COUNTRY = 2000
SOURCE_NOTE = "written with the OpenCage address-formatting templates"


def _order(record: Record) -> str:
    return hashlib.md5(record.id.encode("utf-8"), usedforsecurity=False).hexdigest()


def opencage_record(record: Record) -> Record | None:
    """The record written by OpenCage's template for its country, or None if it cannot be scored."""
    text, shown = render(record.components, record.country)
    words = set(light(text).split())
    kept = {k: v for k, v in shown.items() if light(v) and set(light(v).split()) <= words}
    if not kept or check_render(text, kept):
        return None
    return Record(
        id=record.id,
        country=record.country,
        input=text,
        components=kept,
        source=f"{record.source}; {SOURCE_NOTE}",
        licence=record.licence,
    )


def build(country_dir: Path, limit: int = PER_COUNTRY) -> tuple[list[Record], int]:
    """OpenCage-layout records for one country folder, and how many eval records were skipped."""
    out: list[Record] = []
    skipped = 0
    for record in sorted(load(country_dir / "eval.jsonl"), key=_order):
        if len(out) == limit:
            break
        made = opencage_record(record)
        if made is None:
            skipped += 1
        else:
            out.append(made)
    return out, skipped


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--limit", type=int, default=PER_COUNTRY)
    args = ap.parse_args(argv)
    for country_dir in sorted(p for p in DATA.iterdir() if (p / "eval.jsonl").exists()):
        records, skipped = build(country_dir, args.limit)
        write(country_dir / "opencage.jsonl", records)
        print(f"{country_dir.name}: {len(records)} records, {skipped} skipped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
