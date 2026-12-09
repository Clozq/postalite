"""Matching report (F08): precision and recall of ``same`` on the pair set, per country, with the
threshold tuned on the dev half, plus a timed dedupe of 100,000 addresses.

    python -m bench.match_report --label m3-ultra

Writes ``bench/results/<date>-match-<label>.json`` and ``.md``. Needs postalite installed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import time
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any

from bench.pairs import Pair, build, synthetic_list

ROOT = Path(__file__).resolve().parents[1]
#: Dev precision the chosen threshold must reach (a margin over the 0.98 target on test).
DEV_PRECISION = 0.99
GRID = [round(0.70 + 0.01 * i, 2) for i in range(31)]
DECISIVE_KINDS = ("number", "unit", "unit_dropped")


def precision_recall(rows: Sequence[tuple[Pair, float, str]], threshold: float) -> dict[str, Any]:
    tp = fp = fn = 0
    for pair, score, verdict in rows:
        # The verdict was computed at threshold 0: "same" there means every rule but the score
        # allows it, so the threshold decides.
        said_same = verdict == "same" and score >= threshold
        if said_same and pair.same:
            tp += 1
        elif said_same:
            fp += 1
        elif pair.same:
            fn += 1
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "tp": tp, "fp": fp, "fn": fn}


def score_pairs(pairs: Sequence[Pair]) -> list[tuple[Pair, float, str]]:
    """Each pair with its score and its verdict at threshold 0 (so the grid can be swept)."""
    import postalite  # type: ignore[import-not-found,unused-ignore]

    out = []
    for p in pairs:
        r = postalite.match(p.a, p.b, same_threshold=0.0)
        out.append((p, float(r.score), str(r.verdict)))
    return out


def tune(dev: Sequence[tuple[Pair, float, str]]) -> float:
    """The lowest grid threshold whose dev precision reaches ``DEV_PRECISION``."""
    for t in GRID:
        if precision_recall(dev, t)["precision"] >= DEV_PRECISION:
            return t
    return GRID[-1]


def report(label: str, dedupe_n: int) -> dict[str, Any]:
    import postalite  # type: ignore[import-not-found,unused-ignore]

    pairs = build()
    digest = hashlib.sha256(
        "\n".join(f"{p.country}\t{p.a}\t{p.b}\t{p.same}\t{p.kind}" for p in pairs).encode()
    ).hexdigest()
    scored = score_pairs(pairs)
    dev = [x for x in scored if x[0].half == "dev"]
    test = [x for x in scored if x[0].half == "test"]
    threshold = tune(dev)
    per_country: dict[str, list[tuple[Pair, float, str]]] = defaultdict(list)
    for x in test:
        per_country[x[0].country].append(x)
    mismatches_same = sum(
        1 for p, s, v in scored if p.kind in DECISIVE_KINDS and v == "same" and s >= threshold
    )
    result: dict[str, Any] = {
        "date": date.today().isoformat(),
        "label": label,
        "postalite": postalite.__version__,
        "machine": {
            "cpu": platform.processor() or platform.machine(),
            "python": platform.python_version(),
        },
        "pairs": {"count": len(pairs), "sha256": digest, "dev": len(dev), "test": len(test)},
        "threshold": threshold,
        "test": precision_recall(test, threshold),
        "dev": precision_recall(dev, threshold),
        "per_country": {
            cc: precision_recall(rows, threshold) for cc, rows in sorted(per_country.items())
        },
        "decisive_mismatches_called_same": mismatches_same,
    }
    if dedupe_n:
        addresses, groups = synthetic_list(dedupe_n)
        start = time.perf_counter()
        clusters = postalite.dedupe(addresses, same_threshold=threshold)
        elapsed = time.perf_counter() - start
        cluster_of = {pos: n for n, c in enumerate(clusters) for pos in c}
        kept = sum(len({cluster_of[p] for p in g}) == 1 for g in groups)
        result["dedupe"] = {
            "addresses": len(addresses),
            "seconds": round(elapsed, 2),
            "duplicate_groups": len(groups),
            "groups_kept_together": round(kept / len(groups), 4) if groups else 1.0,
            "clusters": len(clusters),
        }
    return result


def markdown(r: dict[str, Any]) -> str:
    t, pairs = r["test"], r["pairs"]
    lines = [
        f"# postalite matching report, {r['date']} ({r['label']})",
        "",
        f"postalite {r['postalite']}; {pairs['count']} pairs (sha256 {pairs['sha256'][:12]}),"
        f" {pairs['dev']} dev / {pairs['test']} test. Threshold {r['threshold']} tuned on dev"
        f" (lowest in 0.70-1.00 reaching precision {DEV_PRECISION});"
        " postalite's default is set to it.",
        "",
        f"**Test: precision {t['precision']:.3f}, recall {t['recall']:.3f}** for `same`"
        f" (tp {t['tp']}, fp {t['fp']}, fn {t['fn']}). House-number or unit mismatches called"
        f" `same`: {r['decisive_mismatches_called_same']}.",
        "",
        "| Country | Precision | Recall | tp | fp | fn |",
        "|---|---|---|---|---|---|",
    ]
    for cc, x in r["per_country"].items():
        lines.append(
            f"| {cc.upper()} | {x['precision']:.3f} | {x['recall']:.3f}"
            f" | {x['tp']} | {x['fp']} | {x['fn']} |"
        )
    if "dedupe" in r:
        d = r["dedupe"]
        lines += [
            "",
            f"Dedupe: {d['addresses']:,} addresses in {d['seconds']} s on one core;"
            f" {d['groups_kept_together']:.3f} of {d['duplicate_groups']:,} typed duplicates kept"
            f" together; {d['clusters']:,} clusters.",
        ]
    lines += [
        "",
        "Pairs come from the held-out eval sets (bench/pairs.py); their inputs share the eval sets'"
        " layouts, so these numbers are an upper bound until the independent set (F11).",
    ]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--label", default="local")
    ap.add_argument(
        "--dedupe", type=int, default=100_000, help="addresses for the timed dedupe (0 skips)"
    )
    ap.add_argument("--out", type=Path, default=ROOT / "bench" / "results")
    args = ap.parse_args(argv)
    r = report(args.label, args.dedupe)
    stem = args.out / f"{r['date']}-match-{args.label}"
    stem.with_suffix(".json").write_text(json.dumps(r, indent=2) + "\n", encoding="utf-8")
    stem.with_suffix(".md").write_text(markdown(r), encoding="utf-8")
    print(markdown(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
