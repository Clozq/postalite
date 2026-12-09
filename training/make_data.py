"""Build the training data in one command: fetch (only when the cache lacks it), build, check.

    python -m training.make_data --cache ~/postalite-work/cache/training

Writes into the cache: base/us.jsonl.gz, base/gb.jsonl.gz, examples.jsonl.gz, report.json and
manifest.json. The other launch countries' base files come from the bench builders run with
``--train-cache`` (training/README.md); a missing one stops the run before anything is built.
Fails when the spot-check finds a problem, a label has no examples, or fewer than
``--min-examples`` examples were built.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from bench.split import held_out_keys
from training.build import COUNTRIES, FETCHED, SEED, build, examples_path
from training.cache import base_path, default_cache, update_manifest
from training.report import coverage, missing_labels, spot_check

ROOT = Path(__file__).resolve().parents[1]


def eval_sets() -> list[Path]:
    return sorted((ROOT / "bench" / "data").glob("*/*.jsonl"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--cache", type=Path, default=default_cache())
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--release", default="2026-11-18.0", help="Overture release for US")
    ap.add_argument("--us-count", type=int, default=650_000)
    ap.add_argument("--gb-count", type=int, default=450_000)
    ap.add_argument("--pbf", type=Path, help="GB extract already downloaded (kept afterwards)")
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--min-examples", type=int, default=2_000_000)
    args = ap.parse_args(argv)

    missing = [c for c in COUNTRIES if c not in FETCHED and not base_path(args.cache, c).exists()]
    if missing:
        print(f"FAIL: no base file for {', '.join(missing)}; build them first (training/README.md)")
        return 1
    held_out = held_out_keys(eval_sets())
    update_manifest(args.cache, "held_out_sets", [str(p.relative_to(ROOT)) for p in eval_sets()])
    if not base_path(args.cache, "US").exists():
        from training import fetch_us

        fetch_us.fetch(args.cache, args.release, args.us_count, args.threads, held_out)
    if not base_path(args.cache, "GB").exists():
        from training import fetch_gb

        pbf = args.pbf or fetch_gb.download(args.cache / "raw" / "great-britain-latest.osm.pbf")
        try:
            fetch_gb.fetch(args.cache, pbf, args.gb_count, held_out)
        finally:
            if args.pbf is None:  # a download of ours is deleted, whatever happened
                pbf.unlink()

    entry = build(args.cache, args.seed, held_out)
    report = {
        "examples": entry,
        "coverage": coverage(examples_path(args.cache)),
        "spot_check": spot_check(examples_path(args.cache), 200, args.seed),
    }
    (args.cache / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))

    failures = []
    if report["spot_check"]["problems"]:
        failures.append(f"spot-check problems: {report['spot_check']['problems']}")
    if missing_labels(report["coverage"]):
        failures.append(f"labels with no examples: {missing_labels(report['coverage'])}")
    if entry["rows"] < args.min_examples:
        failures.append(f"only {entry['rows']} examples; wanted {args.min_examples}")
    for failure in failures:
        print("FAIL:", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
