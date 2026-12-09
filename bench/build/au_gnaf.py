"""Build the AU eval set (and, optionally, training records) from G-NAF (D-16).

G-NAF is published by Geoscape Australia on data.gov.au under the Open G-NAF End User Licence
Agreement, which forbids using it to build mailing lists; that restriction travels with the data
(NOTICE). This reads the "Standard" pipe-separated tables of a G-NAF release (address detail, street
locality, locality, state), keeps principal, current addresses, and splits them by D-11.

    python -m bench.build.au_gnaf --psv ~/postalite-work/tmp/au/x --release "G-NAF November 2026" \\
        --count 2000 --train-cache ~/postalite-work/cache/training --train-count 150000

Needs the bench venv (duckdb). Delete the downloaded release afterwards.
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from typing import Any

from bench.build.overture import sample
from bench.evalset import Record, write
from bench.render import TEMPLATES, UNIT_WORDS, check_render, render
from bench.split import SQL_EVAL_FILTER, bucket, held_out_keys, usable_for_training

ROOT = Path(__file__).resolve().parents[2]
LICENCE = "LicenseRef-Open-G-NAF-EULA"


def table(folder: Path, name: str) -> str:
    return (
        f"read_csv('{folder}/*_{name}_psv.psv', delim='|', header=true, all_varchar=true, "
        "union_by_name=true)"
    )


def query(folder: Path, want_eval: bool, limit: int) -> str:
    is_eval = SQL_EVAL_FILTER.format(col="'gnaf:' || ad.ADDRESS_DETAIL_PID")
    return f"""
    select ad.ADDRESS_DETAIL_PID as id, ad.BUILDING_NAME as building,
           ad.FLAT_TYPE_CODE as flat_type,
           concat_ws('', ad.FLAT_NUMBER_PREFIX, ad.FLAT_NUMBER, ad.FLAT_NUMBER_SUFFIX) as flat,
           concat_ws('', ad.NUMBER_FIRST_PREFIX, ad.NUMBER_FIRST, ad.NUMBER_FIRST_SUFFIX) as number,
           concat_ws(' ', sl.STREET_NAME, sl.STREET_TYPE_CODE, sl.STREET_SUFFIX_CODE) as street,
           lo.LOCALITY_NAME as locality, st.STATE_ABBREVIATION as state, ad.POSTCODE as postcode
    from {table(folder, "ADDRESS_DETAIL")} ad
    join {table(folder, "STREET_LOCALITY")} sl on ad.STREET_LOCALITY_PID = sl.STREET_LOCALITY_PID
    join {table(folder, "LOCALITY")} lo on ad.LOCALITY_PID = lo.LOCALITY_PID
    join {table(folder, "STATE")} st on lo.STATE_PID = st.STATE_PID
    where ad.DATE_RETIRED is null and ad.ALIAS_PRINCIPAL = 'P' and ad.NUMBER_FIRST is not null
      and sl.STREET_NAME is not null and regexp_full_match(ad.POSTCODE, '[0-9]{{4}}')
      and {"" if want_eval else "not "}({is_eval})
    order by md5(ad.ADDRESS_DETAIL_PID) limit {limit}
    """


def parts_of(row: dict[str, Any]) -> dict[str, str]:
    flat_type = str(row["flat_type"] or "")
    flat = str(row["flat"] or "")
    unit = f"{flat_type} {flat}" if flat and flat_type.lower() in UNIT_WORDS else flat
    parts = {
        "house": str(row["building"] or ""),
        "unit": unit,
        "house_number": str(row["number"]),
        "road": str(row["street"]),
        "city": str(row["locality"]),
        "state": str(row["state"]),
        "postcode": str(row["postcode"]),
    }
    return {k: v.strip() for k, v in parts.items() if v and v.strip()}


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--psv", type=Path, required=True, help="folder of G-NAF Standard tables")
    ap.add_argument("--release", required=True, help='e.g. "G-NAF November 2026"')
    ap.add_argument("--count", type=int, default=2_000)
    ap.add_argument("--train-cache", type=Path)
    ap.add_argument("--train-count", type=int, default=150_000)
    ap.add_argument("--threads", type=int, default=4)
    args = ap.parse_args()

    import duckdb  # type: ignore[import-not-found,unused-ignore]

    con = duckdb.connect()
    con.execute(f"SET threads={args.threads}; SET memory_limit='8GB';")
    source = f"{args.release}, Geoscape Australia via data.gov.au"

    def rows(want_eval: bool, limit: int) -> list[dict[str, Any]]:
        cur = con.execute(query(args.psv, want_eval, limit))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]

    evals: list[Record] = []
    for row in rows(True, args.count * 2):
        rid = f"gnaf:{row['id']}"
        assert bucket(rid) == "eval", rid
        parts = parts_of(row)
        keep = {k: v for k, v in parts.items() if any(k in c for c in TEMPLATES["AU"])}
        text, comps = render(rid, "AU", keep)
        if not check_render(text, comps):
            evals.append(Record(rid, "AU", text, comps, source, LICENCE))
    evals = sample(evals, args.count)
    if len(evals) < args.count:
        raise SystemExit(f"only {len(evals)} AU eval records qualified; wanted {args.count}")
    out = ROOT / "bench" / "data" / "au" / "eval.jsonl"
    write(out, evals)
    print(f"wrote {len(evals)} records to {out}")
    print("states:", dict(Counter(r.components.get("state") for r in evals).most_common()))

    if args.train_cache:
        from training.cache import Base, write_base

        held = held_out_keys(sorted((ROOT / "bench" / "data").glob("*/*.jsonl")))
        bases = [
            Base(f"gnaf:{r['id']}", "AU", parts_of(r), source, LICENCE)
            for r in rows(False, args.train_count * 11 // 10)
        ]
        usable = [
            b for b in bases if usable_for_training(b.id, render(b.id, "AU", b.parts)[1], held)
        ]
        kept = sample(usable, args.train_count)
        meta = {"source": source, "refused_held_out": len(bases) - len(usable)}
        write_base(args.train_cache, "AU", kept, meta)
        print(f"wrote {len(kept)} AU training records to {args.train_cache}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
