"""Build eval sets (and, optionally, training records) for CA, DE, ES, FR and IT from Overture Maps.

Only rows whose recorded source licence D-16 approves are read (proprietary rows never are). One
pass over a country's files returns eval-bucket rows for the eval set and, with ``--train-cache``,
train-bucket rows for F05's training cache, minus any address held out in an eval set.

    python -m bench.build.overture --country fr --count 2000 \\
        --train-cache ~/postalite-work/cache/training --train-count 150000

Needs the bench venv (duckdb). Run at low priority on the heavy-work machine.
"""

from __future__ import annotations

import argparse
import atexit
import hashlib
import re
import shutil
import tempfile
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bench.build.us_overture import BUCKET
from bench.evalset import Record, write
from bench.render import TEMPLATES, check_render, render
from bench.split import SQL_EVAL_FILTER, bucket, held_out_keys, usable_for_training

ROOT = Path(__file__).resolve().parents[2]
Row = dict[str, Any]


def _levels(row: Row) -> list[str]:
    return [str(x["value"]) for x in (row["levels"] or []) if x and x.get("value")]


def _ca(row: Row) -> dict[str, str] | None:
    code = re.sub(r"\s+", "", str(row["postcode"] or "")).upper()
    levels = _levels(row)
    if not re.fullmatch(r"[A-Z]\d[A-Z]\d[A-Z]\d", code) or len(levels) < 2:
        return None
    return {
        "house_number": str(row["number"]),
        "road": str(row["street"]),
        "unit": str(row["unit"] or ""),
        "city": str(row["postal_city"] or levels[1]),
        "state": levels[0],
        "postcode": f"{code[:3]} {code[3:]}",
    }


def _de(row: Row) -> dict[str, str] | None:
    levels = _levels(row)
    code = str(row["postcode"] or "")
    if len(levels) < 2 or (row["is_eval"] and not re.fullmatch(r"\d{5}", code)):
        return None
    suffix = str(row["unit"] or "").strip()  # German sources put the "a" of "1a" here
    number = str(row["number"]) + (suffix if len(suffix) <= 2 and suffix.isalpha() else "")
    return {
        "road": str(row["street"]),
        "house_number": number,
        "postcode": code if re.fullmatch(r"\d{5}", code) else "",
        "city": levels[-1],
    }


def _simple(city_level: int, need_postcode: bool) -> Callable[[Row], dict[str, str] | None]:
    def parts(row: Row) -> dict[str, str] | None:
        levels = _levels(row)
        postcode = str(row["postcode"] or "")
        if not levels or (need_postcode and not re.fullmatch(r"\d{5}", postcode)):
            return None
        return {
            "house_number": str(row["number"]),
            "road": str(row["street"]),
            "postcode": postcode if re.fullmatch(r"\d{5}", postcode) else "",
            "city": str(row["postal_city"] or levels[city_level]),
        }

    return parts


@dataclass(frozen=True)
class Spec:
    licences: tuple[str, ...]
    parts: Callable[[Row], dict[str, str] | None]
    #: SQL an eval row must meet, applied before rows are ranked, so the cap is not spent on rows
    #: ``parts`` would refuse (many German states publish no postcode, for instance).
    eval_where: str = "true"


_FIVE_DIGITS = r"regexp_full_match(coalesce(postcode, ''), '\d{5}')"


SPECS: dict[str, Spec] = {
    "CA": Spec(
        ("CC-BY-4.0",),
        _ca,
        r"regexp_full_match(upper(replace(coalesce(postcode, ''), ' ', '')),"
        r" '[A-Z]\d[A-Z]\d[A-Z]\d')",
    ),
    "DE": Spec(("DL-DE-BY-2.0", "DL-DE-ZERO-2.0", "CC-BY-4.0"), _de, _FIVE_DIGITS),
    "ES": Spec(("CC-BY-4.0",), _simple(0, True), _FIVE_DIGITS),
    "FR": Spec(("etalab-2.0",), _simple(0, True), _FIVE_DIGITS),
    "IT": Spec(("CC-BY-4.0",), _simple(-1, False)),  # many Italian rows carry no postcode
}


def query(country: str, files: list[str], eval_cap: int, train_cap: int) -> str:
    source = f"read_parquet([{', '.join(repr(f) for f in files)}], filename=true)"
    licences = ", ".join(repr(x) for x in SPECS[country].licences)
    is_eval = SQL_EVAL_FILTER.format(col="'overture:' || id")
    return f"""
    with candidates as (
      select id, filename, number, street, unit, postcode, postal_city,
             address_levels as levels, sources[1].license as licence,
             sources[1].dataset as dataset, {is_eval} as is_eval
      from {source}
      where country = '{country}' and sources[1].license in ({licences})
        and number is not null and street is not null
    )
    , rows as (select * from candidates where not is_eval or ({SPECS[country].eval_where}))
    select * from rows
    qualify row_number() over (partition by is_eval order by md5(id))
            <= case when is_eval then {eval_cap} else {train_cap} end
    """


def country_files(con: Any, release: str, country: str) -> list[str]:
    sql = f"""
      select file_name from parquet_metadata('{BUCKET.format(release=release)}')
      where path_in_schema = 'country' group by 1
      having min(stats_min_value) <= '{country}' and max(stats_max_value) >= '{country}'
      order by 1"""
    return [r[0] for r in con.execute(sql).fetchall()]


def sample(records: list[Any], count: int) -> list[Any]:
    """The first ``count`` by id hash: an even spread that does not depend on read order."""
    keyed = sorted(records, key=lambda r: hashlib.sha256(r.id.encode()).hexdigest())
    return sorted(keyed[:count], key=lambda r: r.id)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--country", required=True, choices=[c.lower() for c in SPECS])
    ap.add_argument("--release", default="2026-11-18.0")
    ap.add_argument("--count", type=int, default=2_000)
    ap.add_argument("--train-cache", type=Path)
    ap.add_argument("--train-count", type=int, default=150_000)
    ap.add_argument("--threads", type=int, default=4)
    args = ap.parse_args()
    country = args.country.upper()
    spec = SPECS[country]

    import duckdb  # type: ignore[import-not-found,unused-ignore]

    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs; SET s3_region='us-west-2';")
    con.execute(f"SET threads={args.threads}; SET memory_limit='8GB';")
    # Spill to a private folder under TMPDIR, not a relative .tmp that other tools may clean.
    spill = tempfile.mkdtemp(prefix="duckdb-")
    atexit.register(shutil.rmtree, spill, True)
    con.execute(f"SET temp_directory='{spill}'; SET preserve_insertion_order=false;")
    files = country_files(con, args.release, country)
    # One ranking by id hash over the whole country (a country's rows sit in few of the files, so a
    # per-file cap starves it); headroom for rows that fail to render or are held out.
    train_cap = args.train_count * 13 // 10 if args.train_cache else 0
    cursor = con.execute(query(country, files, args.count * 3, train_cap))
    cols = [d[0] for d in cursor.description]
    source_of = f"via Overture {args.release}"

    evals: list[Record] = []
    trains: list[tuple[str, dict[str, str], str, str]] = []
    while batch := cursor.fetchmany(50_000):
        for raw in (dict(zip(cols, r)) for r in batch):
            rid = f"overture:{raw['id']}"
            parts = spec.parts(raw)
            if parts is None:
                continue
            parts = {k: v.strip() for k, v in parts.items() if v and v.strip()}
            source = f"OpenAddresses {raw['dataset']} {source_of}"
            if raw["is_eval"]:
                assert bucket(rid) == "eval", rid
                keep = {k: v for k, v in parts.items() if any(k in c for c in TEMPLATES[country])}
                text, comps = render(rid, country, keep)
                if not check_render(text, comps):
                    evals.append(Record(rid, country, text, comps, source, str(raw["licence"])))
            else:
                trains.append((rid, parts, source, str(raw["licence"])))

    evals = sample(evals, args.count)
    if len(evals) < args.count:
        raise SystemExit(f"only {len(evals)} {country} eval records qualified; wanted {args.count}")
    out = ROOT / "bench" / "data" / country.lower() / "eval.jsonl"
    write(out, evals)
    print(f"wrote {len(evals)} records from {len(files)} files to {out}")
    print("licences:", dict(Counter(r.licence for r in evals).most_common()))

    if args.train_cache:
        from training.cache import Base, write_base

        held = held_out_keys(sorted((ROOT / "bench" / "data").glob("*/*.jsonl")))
        bases = [Base(rid, country, p, src, lic) for rid, p, src, lic in trains]
        usable = [
            b for b in bases if usable_for_training(b.id, render(b.id, country, b.parts)[1], held)
        ]
        kept = sample(usable, args.train_count)
        meta = {
            "source": f"Overture Maps addresses {args.release} ({', '.join(spec.licences)})",
            "refused_held_out": len(bases) - len(usable),
        }
        write_base(args.train_cache, country, kept, meta)
        print(f"wrote {len(kept)} {country} training records to {args.train_cache}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
