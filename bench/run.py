"""Run every available parser over the eval sets; write a dated JSON result and a markdown table.

    python -m bench.run [--tools libpostal,usaddress] [--sets bench/data/us/eval.jsonl ...]
                        [--label m3-ultra]

Each tool runs in its own subprocess so its peak memory is measured alone. A tool that is not
installed is listed as skipped with the reason.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import platform
import random
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from bench import runners
from bench.evalset import LABELS, OPTIONAL_LABELS, Record, file_sha256, load, scored_labels
from bench.metrics import Score, percentile, score_record
from bench.runners.base import Runner, components

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SETS = sorted((ROOT / "bench" / "data").glob("*/*.jsonl"))
DEFAULT_OUT = ROOT / "bench" / "results"
SEED = 20261208
WARMUP = 20


def set_name(path: Path) -> str:
    return f"{path.parent.name}/{path.stem}"


def select(records: list[Record], limit: int | None, seed: int) -> list[Record]:
    if limit is None or limit >= len(records):
        return records
    return sorted(random.Random(seed).sample(records, limit), key=lambda r: r.id)


def peak_rss_bytes() -> int | None:
    if sys.platform == "win32":  # no resource module
        return None
    import resource

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak if sys.platform == "darwin" else peak * 1024)


def run_tool(runner: Runner, sets: Sequence[Path], limit: int | None, seed: int) -> dict[str, Any]:
    """Score one runner on every set it supports. Runs in the worker process."""
    runner.setup()
    out: dict[str, Any] = {}
    for path in sets:
        records = select(list(load(path)), limit, seed)
        if not records or not runner.supports(records[0].country):
            continue
        for r in records[:WARMUP]:
            runner.parse(r.input)
        labels = scored_labels(records)
        score, times, errors = Score(), [], 0
        for r in records:
            start = time.perf_counter_ns()
            try:
                pairs = runner.parse(r.input)
            except Exception:  # noqa: BLE001 - a crash on one address is scored as an empty answer
                pairs, errors = [], errors + 1
            times.append((time.perf_counter_ns() - start) / 1e6)
            score.add(*score_record(r.components, components(pairs), labels))
        out[set_name(path)] = summarize(score, times, errors)
    return out


def summarize(score: Score, times_ms: list[float], errors: int) -> dict[str, Any]:
    micro = score.micro
    return {
        "records": score.records,
        "errors": errors,
        "exact_match": round(score.exact_match, 4),
        "micro": {
            "precision": round(micro.precision, 4),
            "recall": round(micro.recall, 4),
            "f1": round(micro.f1, 4),
        },
        "labels": {
            label: {
                "precision": round(c.precision, 4),
                "recall": round(c.recall, 4),
                "f1": round(c.f1, 4),
                "tp": c.tp,
                "fp": c.fp,
                "fn": c.fn,
            }
            for label, c in score.labels.items()
            if c.tp + c.fp + c.fn
        },
        "latency_ms": {
            "p50": round(percentile(times_ms, 50), 4),
            "p95": round(percentile(times_ms, 95), 4),
        },
    }


def worker(name: str, sets: Sequence[Path], limit: int | None, seed: int) -> dict[str, Any]:
    runner = runners.get(name)
    result = run_tool(runner, sets, limit, seed)
    return {
        "status": "ok",
        "version": runner.version(),
        "install_bytes": runner.install_bytes(),
        "peak_rss_bytes": peak_rss_bytes(),
        "sets": result,
    }


def run_in_subprocess(
    name: str, sets: Sequence[Path], limit: int | None, seed: int
) -> dict[str, Any]:
    cmd = [
        sys.executable,
        "-m",
        "bench.run",
        "--worker",
        name,
        "--seed",
        str(seed),
        "--sets",
        *map(str, sets),
    ]
    if limit is not None:
        cmd += ["--limit", str(limit)]
    done = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)  # noqa: S603
    if done.returncode != 0:
        tail = done.stderr.strip().splitlines()[-3:]
        return {"status": "failed", "reason": " | ".join(tail)}
    parsed: dict[str, Any] = json.loads(done.stdout.strip().splitlines()[-1])
    return parsed


#: The product brief's budgets for postalite itself; going past one fails ``make bench``.
SIZE_BUDGET_BYTES = 50_000_000
P50_BUDGET_MS = 1.0


def budget_failures(result: dict[str, Any]) -> list[str]:
    """Why postalite's numbers in ``result`` break a budget (empty when within, or not run)."""
    if "postalite" not in result["tools"]:
        return []  # not asked for in this run
    tool = result["tools"]["postalite"]
    if tool.get("status") != "ok" or not tool.get("sets"):
        reason = tool.get("reason", "no sets scored")
        return [f"postalite was not measured ({tool.get('status')}: {reason})"]
    failures = []
    size = tool.get("install_bytes")
    if size is not None and size > SIZE_BUDGET_BYTES:
        failures.append(f"install size {size / 1e6:.1f} MB > {SIZE_BUDGET_BYTES / 1e6:.0f} MB")
    for name, scores in tool["sets"].items():
        p50 = scores["latency_ms"]["p50"]
        if p50 > P50_BUDGET_MS:
            failures.append(f"{name}: p50 {p50:.3f} ms > {P50_BUDGET_MS} ms")
    return failures


def cpu_name() -> str:
    try:
        if sys.platform == "darwin":
            return subprocess.run(  # noqa: S603
                ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        if sys.platform.startswith("linux"):
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except (OSError, subprocess.CalledProcessError):
        pass
    return platform.processor() or platform.machine()


def machine() -> dict[str, Any]:
    """What the numbers were measured on. No host name or user name."""
    ram = None
    if sys.platform != "win32":  # no sysconf on Windows
        try:
            ram = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        except (ValueError, OSError):
            ram = None
    return {
        "os": f"{platform.system()} {platform.release()}",
        "arch": platform.machine(),
        "cpu": cpu_name(),
        "cpu_count": os.cpu_count(),
        "ram_bytes": ram,
        "python": platform.python_version(),
    }


def collect(
    tools: Sequence[Runner],
    sets: Sequence[Path],
    limit: int | None,
    seed: int,
    label: str,
    in_process: bool = False,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "label": label,
        "seed": seed,
        "limit": limit,
        "labels_scored": list(LABELS),
        "optional_labels": list(OPTIONAL_LABELS),  # scored only on sets whose records have them
        "machine": machine(),
        "sets": [
            {"name": set_name(p), "sha256": file_sha256(p), "records": sum(1 for _ in load(p))}
            for p in sets
        ],
        "tools": {},
    }
    for runner in tools:
        if not runner.available():
            result["tools"][runner.name] = {"status": "skipped", "reason": "not installed"}
        elif in_process:
            result["tools"][runner.name] = {
                "status": "ok",
                "version": runner.version(),
                "install_bytes": runner.install_bytes(),
                "peak_rss_bytes": None,
                "sets": run_tool(runner, sets, limit, seed),
            }
        else:
            result["tools"][runner.name] = run_in_subprocess(runner.name, sets, limit, seed)
    return result


def _label_cell(counts: dict[str, Any] | None) -> str:
    """F1 for labels the set has; a label the set never has shows its false positives instead."""
    if counts is None:
        return ""
    if counts["tp"] + counts["fn"] == 0:
        return f"{counts['fp']} fp"
    return f"{counts['f1']:.3f}"


def _mb(n: int | None) -> str:
    return "n/a" if n is None else f"{n / 1e6:,.1f}"


CAVEATS = (
    "Read with care: eval inputs are written from their components in the same country layouts"
    " postalite's training data uses, so postalite is favoured on clean sets. The opencage sets use"
    " OpenCage's templates, which mostly match those layouts, so they are not an independent test;"
    " no set here is human-written. Each set's coverage limits are in bench/README.md (CA is"
    " Québec only; IN's OSM labels are noisy)."
)


def markdown(result: dict[str, Any]) -> str:
    m = result["machine"]
    lines = [
        f"# postalite benchmark, {result['date'][:10]} ({result['label']})",
        "",
        f"Machine: {m['cpu']}, {m['cpu_count']} cores, {_mb(m['ram_bytes'])} MB RAM, "
        f"{m['os']}, Python {m['python']}. "
        f"Seed {result['seed']}. Latency is one address at a time on one thread.",
        "",
        CAVEATS,
        "",
        "| Tool | Version | Install MB | Peak RSS MB |",
        "|---|---|---|---|",
    ]
    for name, t in result["tools"].items():
        if t["status"] == "ok":
            size, rss = _mb(t["install_bytes"]), _mb(t["peak_rss_bytes"])
            lines.append(f"| {name} | {t['version']} | {size} | {rss} |")
        else:
            lines.append(f"| {name} | {t['status']}: {t.get('reason', '')} | | |")
    for s in result["sets"]:
        scored = [t.get("sets", {}).get(s["name"]) for t in result["tools"].values()]
        extra = [lab for lab in OPTIONAL_LABELS if any(r and lab in r["labels"] for r in scored)]
        cols = [*LABELS, *extra]
        lines += [
            "",
            f"## {s['name']} ({s['records']} records, sha256 {s['sha256'][:12]})",
            "",
            "| Tool | F1 | Exact | " + " | ".join(cols) + " | p50 ms | p95 ms |",
            "|---|---|---|" + "---|" * len(cols) + "---|---|",
        ]
        for name, t in result["tools"].items():
            r = t.get("sets", {}).get(s["name"])
            if r is None:
                continue
            per = [_label_cell(r["labels"].get(lab)) for lab in cols]
            lines.append(
                f"| {name} | {r['micro']['f1']:.3f} | {r['exact_match']:.3f} | "
                + " | ".join(per)
                + f" | {r['latency_ms']['p50']:.3f} | {r['latency_ms']['p95']:.3f} |"
            )
    return "\n".join(lines) + "\n"


def write(result: dict[str, Any], out: Path) -> tuple[Path, Path]:
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{result['date'][:10]}-{result['label']}"
    json_path, md_path = out / f"{stem}.json", out / f"{stem}.md"
    json_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    md_path.write_text(markdown(result), encoding="utf-8", newline="\n")
    return json_path, md_path


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--tools", help="comma-separated runner names (default: all)")
    ap.add_argument("--sets", nargs="+", type=Path, default=DEFAULT_SETS)
    ap.add_argument("--limit", type=int, help="score a seeded sample of this many records per set")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument(
        "--label", default="local", help="machine tag for the file name (a model, not a host name)"
    )
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--worker", help=argparse.SUPPRESS)
    args = ap.parse_args(argv)

    if args.worker:
        print(json.dumps(worker(args.worker, args.sets, args.limit, args.seed)))
        return 0
    names = args.tools.split(",") if args.tools else [cls.name for cls in runners.ALL]
    result = collect([runners.get(n) for n in names], args.sets, args.limit, args.seed, args.label)
    json_path, md_path = write(result, args.out)
    print(f"wrote {json_path.relative_to(ROOT) if json_path.is_relative_to(ROOT) else json_path}")
    print(md_path.read_text(encoding="utf-8"))
    failures = budget_failures(result)
    for failure in failures:
        print("BUDGET FAIL:", failure)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
