"""Build the US eval set from Overture Maps' addresses theme (D-15).

Reads only the needed columns straight from Overture's public S3 bucket with DuckDB (nothing is
downloaded to disk), keeps rows whose source licence is approved in DATA_LICENSES.md, keeps only
eval-bucket ids (D-11), and writes a spread of complete addresses.

    python -m bench.build.us_overture --release 2026-11-18.0 --count 10000

Needs the bench venv (duckdb). Run at low priority on the heavy-work machine.
"""

from __future__ import annotations

import argparse
import hashlib
from collections import Counter
from pathlib import Path

from bench.evalset import Record, write
from bench.render import check_render, render
from bench.split import SQL_EVAL_FILTER, bucket

ROOT = Path(__file__).resolve().parents[2]
BUCKET = "s3://overturemaps-us-west-2/release/{release}/theme=addresses/type=address/*.parquet"

#: National Address Database rows (public domain), minus every state USDOT has flagged, wholly or
#: in part, as possibly not public domain in any list we found (2021, older and June 2025 status
#: pages). Partly flagged states are dropped whole, because the parts cannot be told apart here.
NAD_PROVIDER = "us_dot"
NAD_EXCLUDED_STATES = (
    "CO", "HI", "IL", "KS", "KY", "MD", "MI", "MN", "ND", "NH", "OR", "SC", "SD",
)  # fmt: skip

#: OpenAddresses rows: licences that are not share-alike (DATA_LICENSES.md, US rows).
OA_LICENCES = (
    "LicenseRef-Public-Domain-US",
    "LicenseRef-Public-Domain-US-FL-Law",
    "CC0-1.0",
    "PDDL-1.0",
    "CC-BY-4.0",
)


def query(release: str, files: list[str], per_file: int) -> str:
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
      where country = 'US' and {eval_filter}
    )
    select * from rows
    where number is not null and street is not null and city is not null
      and state is not null and regexp_full_match(postcode, '[0-9]{{5}}(-[0-9]{{4}})?')
      and ((provider = '{NAD_PROVIDER}' and licence = 'LicenseRef-Public-Domain-US'
            and state not in ({excluded}))
           or (provider = 'open_addresses' and licence in ({licences})))
    qualify row_number() over (partition by filename order by md5(id)) <= {per_file}
    """


def us_files(con: object, release: str) -> list[str]:
    """Files whose country statistics can contain US; read from Parquet metadata only."""
    sql = f"""
      select file_name from parquet_metadata('{BUCKET.format(release=release)}')
      where path_in_schema = 'country' group by 1
      having min(stats_min_value) <= 'US' and max(stats_max_value) >= 'US' order by 1"""
    return [r[0] for r in con.execute(sql).fetchall()]  # type: ignore[attr-defined]


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--release", default="2026-11-18.0")
    ap.add_argument("--count", type=int, default=10_000)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--out", type=Path, default=ROOT / "bench" / "data" / "us" / "eval.jsonl")
    args = ap.parse_args()

    import duckdb  # type: ignore[import-not-found,unused-ignore]

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    con.execute(f"SET threads={args.threads}; SET memory_limit='8GB';")
    files = us_files(con, args.release)
    per_file = args.count * 2 // len(files) + 1
    rows = con.execute(query(args.release, files, per_file)).fetchall()
    cols = [d[0] for d in con.description]

    records: list[Record] = []
    licences: Counter[str] = Counter()
    states: Counter[str] = Counter()
    for raw in sorted((dict(zip(cols, r)) for r in rows), key=lambda r: str(r["id"])):
        rid = f"overture:{raw['id']}"
        assert bucket(rid) == "eval", rid  # the SQL filter and the Python rule must agree
        parts = {
            "house_number": raw["number"],
            "road": raw["street"],
            "unit": raw["unit"] or "",
            "city": raw["city"],
            "state": raw["state"],
            "postcode": raw["postcode"],
        }
        text, comps = render(rid, "US", parts)
        if check_render(text, comps):
            continue
        source = (
            "NAD (USDOT)" if raw["provider"] == NAD_PROVIDER else f"OpenAddresses {raw['dataset']}"
        )
        records.append(
            Record(rid, "US", text, comps, f"{source} via Overture {args.release}", raw["licence"])
        )

    # An even spread over files, then the first ``count`` by id hash.
    records = sorted(records, key=lambda r: bucket_key(r.id))[: args.count]
    records.sort(key=lambda r: r.id)
    if len(records) < args.count:
        raise SystemExit(f"only {len(records)} records qualified; wanted {args.count}")
    for r in records:
        licences[r.licence] += 1
        states[r.components["state"]] += 1
    write(args.out, records)
    print(f"wrote {len(records)} records from {len(files)} files to {args.out}")
    print("licences:", dict(licences.most_common()))
    print("states:", dict(states.most_common()))
    return 0


def bucket_key(record_id: str) -> str:
    return hashlib.sha256(record_id.encode()).hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
