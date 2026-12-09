"""Fetch US training records from Overture Maps' addresses theme (D-15) into the cache.

Same source and licence filter as the US eval set (bench/build/us_overture.py), but only
train-bucket ids (D-11), and only addresses not held out under another id (F04's training rule).
DuckDB reads the needed columns straight from Overture's public bucket; nothing raw is kept.
Needs the bench venv (duckdb). Run at low priority on the heavy-work machine.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

from bench.build.us_overture import (
    BUCKET,
    NAD_EXCLUDED_STATES,
    NAD_PROVIDER,
    OA_LICENCES,
    us_files,
)
from bench.render import render
from bench.split import SQL_EVAL_FILTER, usable_for_training
from training.cache import Base, write_base


def query(files: list[str], per_file: int) -> str:
    source = f"read_parquet([{', '.join(repr(f) for f in files)}], filename=true)"
    excluded = ", ".join(repr(s) for s in NAD_EXCLUDED_STATES)
    licences = ", ".join(repr(x) for x in OA_LICENCES)
    eval_filter = SQL_EVAL_FILTER.format(col="'overture:' || id")
    return f"""
    with rows as (
      select id, filename, number, street, unit, postcode,
             coalesce(postal_city, address_levels[2].value) as city,
             address_levels[1].value as state,
             sources[1].provider as provider, sources[1].license as licence,
             sources[1].dataset as dataset
      from {source}
      where country = 'US' and not ({eval_filter})
    )
    select * from rows
    where number is not null and street is not null and city is not null
      and state is not null and regexp_full_match(postcode, '[0-9]{{5}}(-[0-9]{{4}})?')
      and ((provider = '{NAD_PROVIDER}' and licence = 'LicenseRef-Public-Domain-US'
            and state not in ({excluded}))
           or (provider = 'open_addresses' and licence in ({licences})))
    qualify row_number() over (partition by filename order by md5(id)) <= {per_file}
    """


def fetch(cache: Path, release: str, count: int, threads: int, held_out: frozenset[str]) -> int:
    """Writes ``count`` US base records to the cache; returns how many were refused as held out."""
    import duckdb  # type: ignore[import-not-found,unused-ignore]

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    con.execute(
        f"SET threads={threads}; SET memory_limit='8GB'; SET preserve_insertion_order=false;"
    )
    files = us_files(con, release)
    per_file = count * 13 // 10 // len(files) + 1
    cursor = con.execute(query(files, per_file))
    cols = [d[0] for d in cursor.description]

    kept: list[tuple[str, Base]] = []
    refused = 0
    while batch := cursor.fetchmany(50_000):
        for row in batch:
            raw = dict(zip(cols, row))
            rid = f"overture:{raw['id']}"
            parts = {
                "house_number": str(raw["number"]),
                "road": str(raw["street"]),
                "unit": str(raw["unit"] or ""),
                "city": str(raw["city"]),
                "state": str(raw["state"]),
                "postcode": str(raw["postcode"]),
            }
            parts = {k: v for k, v in parts.items() if v.strip()}
            _, comps = render(rid, "US", parts)
            if not usable_for_training(rid, comps, held_out):
                refused += 1
                continue
            name = "NAD (USDOT)" if raw["provider"] == NAD_PROVIDER else "OpenAddresses"
            source = f"{name} {raw['dataset']} via Overture {release}"
            key = hashlib.sha256(rid.encode()).hexdigest()
            kept.append((key, Base(rid, "US", parts, source, str(raw["licence"]))))
    kept.sort(key=lambda x: x[0])
    if len(kept) < count:
        raise SystemExit(f"only {len(kept)} US records qualified; wanted {count}")
    write_base(
        cache,
        "US",
        [b for _, b in kept[:count]],
        {"source": f"Overture Maps addresses {release}", "url": BUCKET.format(release=release),
         "files": len(files), "refused_held_out": refused},
    )  # fmt: skip
    return refused
