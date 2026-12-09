"""Write BENCHMARK.md, its charts and the README's summary from committed result files only.

Every number on the page comes from the parser result and the matching result passed in (by default
the newest of each in ``bench/results/``), and each table names its file. The same files always give
the same page, byte for byte (tests/python/test_bench_report.py).

    python -m bench.report      # rewrites BENCHMARK.md, bench/results/charts/, README's summary
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
from collections.abc import Sequence
from functools import cache
from html import escape
from pathlib import Path
from typing import Any

from bench.evalset import load as load_records
from bench.metrics import light

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "bench" / "results"
CHARTS = RESULTS / "charts"
PAGE = ROOT / "BENCHMARK.md"
README = ROOT / "README.md"
README_START, README_END = "<!-- benchmark:start -->", "<!-- benchmark:end -->"

COUNTRIES = ("us", "gb", "ca", "au", "in", "de", "fr", "es", "it", "br")
NAMES = {
    "us": "United States",
    "gb": "Great Britain",
    "ca": "Canada (Québec)",
    "au": "Australia",
    "in": "India",
    "de": "Germany",
    "fr": "France",
    "es": "Spain",
    "it": "Italy",
    "br": "Brazil",
}
KINDS = ("eval", "messy", "opencage")
KIND_NAMES = {"eval": "clean", "messy": "messy", "opencage": "OpenCage-layout"}
DATA = ROOT / "bench" / "data"
# A rerun reproduces speed if every set's p50 is within this factor of the committed one.
SPEED_TOLERANCE = 2.0
TOOLS = ("postalite", "libpostal", "usaddress", "deepparse")
# Categorical slots 1-4 of the dataviz reference palette, in fixed order, light and dark steps.
COLOURS = {
    "postalite": ("#257de0", "#338ced"),
    "libpostal": ("#f47230", "#e76624"),
    "usaddress": ("#00b894", "#00a888"),
    "deepparse": ("#f2a600", "#d28e05"),
}
SIZE_TARGET_MB = 50.0
P50_TARGET_MS = 1.0


def committed_result() -> Path:
    """The result file the committed BENCHMARK.md was generated from (the newest if no page)."""
    if PAGE.exists():
        found = re.search(r"\]\((bench/results/[^)]+\.json)\)", PAGE.read_text(encoding="utf-8"))
        if found:
            return ROOT / found.group(1)
    return newest("*.json", exclude="-match-")


def newest(pattern: str, exclude: str | None = None) -> Path:
    paths = sorted(p for p in RESULTS.glob(pattern) if not (exclude and exclude in p.name))
    if not paths:
        raise FileNotFoundError(f"no result file matches bench/results/{pattern}")
    return paths[-1]


def load(path: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return loaded


def rel(path: Path) -> str:
    resolved = path.resolve()
    return resolved.relative_to(ROOT).as_posix() if resolved.is_relative_to(ROOT) else str(path)


def link(path: Path) -> str:
    return f"[{rel(path)}]({rel(path)})"


def f1(result: dict[str, Any], tool: str, set_name: str) -> float | None:
    t = result["tools"].get(tool, {})
    scored = t.get("sets", {}).get(set_name) if t.get("status") == "ok" else None
    return None if scored is None else float(scored["micro"]["f1"])


def tools_run(result: dict[str, Any]) -> list[str]:
    return [t for t in TOOLS if result["tools"].get(t, {}).get("status") == "ok"]


def mb(n: int | None) -> str:
    return "n/a" if n is None else f"{n / 1e6:,.1f}"


def cell(value: float | None) -> str:
    return "" if value is None else f"{value:.3f}"


def median_p95(result: dict[str, Any], tool: str) -> float:
    sets = result["tools"][tool]["sets"].values()
    return float(statistics.median(s["latency_ms"]["p95"] for s in sets))


def median_p50(result: dict[str, Any], tool: str) -> float:
    sets = result["tools"][tool]["sets"].values()
    return float(statistics.median(s["latency_ms"]["p50"] for s in sets))


# ---------------------------------------------------------------- charts (plain SVG text)


def _svg(width: int, height: int, title: str, body: list[str], tools: Sequence[str]) -> str:
    light = "".join(f".{t}{{fill:{COLOURS[t][0]}}}" for t in tools)
    dark = "".join(f".{t}{{fill:{COLOURS[t][1]}}}" for t in tools)
    style = (
        "text{font:12px system-ui,-apple-system,'Segoe UI',sans-serif;fill:#191919}"
        ".muted{fill:#666666}.grid{stroke:#e7e7e7;stroke-width:1}.bg{fill:#ffffff}"
        f"{light}"
        "@media (prefers-color-scheme:dark){text{fill:#efefef}.muted{fill:#9c9c9c}"
        f".grid{{stroke:#303030}}.bg{{fill:#191919}}{dark}}}"
    )
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">',
            f"<title>{escape(title)}</title>",
            f"<style>{style}</style>",
            f'<rect class="bg" width="{width}" height="{height}"/>',
            *body,
            "</svg>",
            "",
        ]
    )


def _legend(tools: Sequence[str], y: int) -> list[str]:
    out, x = [], 16
    for t in tools:
        out.append(f'<rect class="{t}" x="{x}" y="{y - 9}" width="10" height="10" rx="2"/>')
        out.append(f'<text x="{x + 15}" y="{y}">{t}</text>')
        x += 30 + 8 * len(t)
    return out


def _bar(tool: str, x0: float, y: float, w: float, h: float, tip: str) -> str:
    # 4px rounding on the data end only: a square-ended rect under a rounded one
    w = max(w, 1.0)
    r = min(4.0, w / 2)
    return (
        f'<g class="{tool}"><title>{escape(tip)}</title>'
        f'<rect x="{x0:.1f}" y="{y:.1f}" width="{max(w - r, 0.5):.1f}" height="{h:.1f}"/>'
        f'<rect x="{x0:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r:.1f}"/></g>'
    )


def accuracy_chart(result: dict[str, Any], kind: str) -> str:
    tools = tools_run(result)
    left, right, bar, gap, top = 130, 70, 9, 2, 46
    plot = 420
    rows: list[tuple[str, list[tuple[str, float]]]] = []
    for cc in COUNTRIES:
        vals = [(t, v) for t in tools if (v := f1(result, t, f"{cc}/{kind}")) is not None]
        if vals:
            rows.append((cc, vals))
    height = top + sum(len(v) * (bar + gap) + 14 for _, v in rows) + 30
    width = left + plot + right
    title = f"Per-component F1 on the {KIND_NAMES[kind]} sets, by country and parser (0 to 1)"
    body = [f'<text x="16" y="20">{escape(title)}</text>', *_legend(tools, 38)]
    for i in range(0, 11, 2):
        x = left + plot * i / 10
        y1, y2 = top - 4, height - 26
        body.append(f'<line class="grid" x1="{x:.1f}" y1="{y1}" x2="{x:.1f}" y2="{y2}"/>')
        body.append(
            f'<text class="muted" x="{x:.1f}" y="{height - 10}" text-anchor="middle">'
            f"{i / 10:.1f}</text>"
        )
    y = float(top)
    for cc, vals in rows:
        mid = y + len(vals) * (bar + gap) / 2
        body.append(f'<text x="{left - 8}" y="{mid + 4:.1f}" text-anchor="end">{NAMES[cc]}</text>')
        for tool, v in vals:
            tip = f"{NAMES[cc]}, {tool}: F1 {v:.3f}"
            body.append(_bar(tool, left, y, plot * v, bar, tip))
            body.append(
                f'<text class="muted" x="{left + plot * v + 4:.1f}" y="{y + bar - 1:.1f}" '
                f'style="font-size:10px">{v:.3f}</text>'
            )
            y += bar + gap
        y += 14
    return _svg(width, height, title, body, tools)


def simple_chart(title: str, values: list[tuple[str, float]], unit: str, digits: int) -> str:
    left, right, bar, gap, top, plot = 90, 110, 18, 6, 34, 380
    tools = [t for t, _ in values]
    hi = max(v for _, v in values)
    height = top + len(values) * (bar + gap) + 10
    body = [f'<text x="16" y="20">{escape(title)}</text>']
    y = float(top)
    for tool, v in values:
        w = plot * v / hi
        label = f"{v:,.{digits}f} {unit}"
        body.append(f'<text x="{left - 8}" y="{y + 13:.1f}" text-anchor="end">{tool}</text>')
        body.append(_bar(tool, left, y, w, bar, f"{tool}: {label}"))
        x = left + max(w, 1) + 6
        body.append(f'<text class="muted" x="{x:.1f}" y="{y + 13:.1f}">{label}</text>')
        y += bar + gap
    return _svg(left + plot + right, int(height), title, body, tools)


# ---------------------------------------------------------------- page


def targets(result: dict[str, Any], src: str) -> list[str]:
    lines = [
        "## Targets",
        "",
        f"The launch targets from the product brief, checked against {src}. "
        "Accuracy is met for a country only when postalite's F1 is at least libpostal's on every "
        "set kind (and usaddress's, in the US); the gap is postalite minus the other tool.",
        "",
        "| Country | Set | postalite | libpostal | Gap | usaddress | Gap | Met |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for cc in COUNTRIES:
        for kind in KINDS:
            name = f"{cc}/{kind}"
            p, lp, ua = (f1(result, t, name) for t in ("postalite", "libpostal", "usaddress"))
            if p is None:
                continue
            gaps = [p - lp if lp is not None else None, p - ua if ua is not None else None]
            met = all(g is None or g >= 0 for g in gaps)
            gap_cells = ["" if g is None else f"{g:+.3f}" for g in gaps]
            lines.append(
                f"| {NAMES[cc]} | {KIND_NAMES[kind]} | {cell(p)} | {cell(lp)} | {gap_cells[0]} "
                f"| {cell(ua)} | {gap_cells[1]} | {'yes' if met else '**no**'} |"
            )
    pl = result["tools"]["postalite"]
    size = pl["install_bytes"] / 1e6
    worst = max(s["latency_ms"]["p50"] for s in pl["sets"].values())
    lines += [
        "",
        "| Target | Measured | Met |",
        "|---|---|---|",
        f"| Model and data at most {SIZE_TARGET_MB:.0f} MB, all launch countries | install "
        f"{size:,.1f} MB (package, dependencies and model) | "
        f"{'yes' if size <= SIZE_TARGET_MB else '**no**'} |",
        f"| p50 at most {P50_TARGET_MS:g} ms per address, one thread | slowest set's p50 "
        f"{worst:.3f} ms | {'yes' if worst <= P50_TARGET_MS else '**no**'} |",
        "| No-compiler install on Linux, macOS and Windows | not measured by the benchmark: the "
        "release workflows install each wheel and npm binary on its own OS | macOS here; the "
        "rest at the first CI run |",
        "",
    ]
    return lines


WEAK_F1 = 0.95
WEAK_SUPPORT = 20


def weak_spots(result: dict[str, Any], src: str) -> list[str]:
    """Every set and label where postalite's F1 is under WEAK_F1 (labels with at least
    WEAK_SUPPORT true values), worst first, with libpostal's F1 on the same set for comparison."""
    rows = []
    for name, scored in result["tools"]["postalite"]["sets"].items():
        for label, s in scored["labels"].items():
            if s["tp"] + s["fn"] >= WEAK_SUPPORT and s["f1"] < WEAK_F1:
                lp = result["tools"].get("libpostal", {}).get("sets", {}).get(name, {})
                other = lp.get("labels", {}).get(label, {}).get("f1")
                rows.append((s["f1"], name, label, s["tp"] + s["fn"], other))
    lines = [
        "## Where postalite is weakest",
        "",
        f"Every set and label where postalite's F1 is under {WEAK_F1} (with at least "
        f"{WEAK_SUPPORT} true values), from {src}.",
        "",
    ]
    if not rows:
        return [*lines, "None.", ""]
    lines += [
        "| Set | Label | True values | postalite F1 | libpostal F1 |",
        "|---|---|---|---|---|",
    ]
    for f, name, label, support, other in sorted(rows):
        lines.append(f"| {name} | {label} | {support:,} | {f:.3f} | {cell(other)} |")
    return [*lines, ""]


def page(result: dict[str, Any], rpath: Path, match: dict[str, Any], mpath: Path) -> str:
    src = link(rpath)
    m = result["machine"]
    tools = tools_run(result)
    pl = result["tools"]["postalite"]
    lp = result["tools"].get("libpostal", {})
    lines = [
        "# Benchmark",
        "",
        "<!-- Generated by `python -m bench.report` from the result files it names; edit those, "
        "not this page. -->",
        "",
        f"postalite against libpostal, usaddress (US only) and deepparse on the ten launch "
        f"countries. Run {result['date'][:10]} on {m['cpu']} ({m['cpu_count']} cores, "
        f"{m['os']}, Python {m['python']}); results: {src}.",
        "",
        "## Size, memory and speed",
        "",
        "| Tool | Version | Install MB | Peak memory MB | Median p50 ms | Median p95 ms |",
        "|---|---|---|---|---|---|",
    ]
    for t in tools:
        r = result["tools"][t]
        lines.append(
            f"| {t} | {r['version']} | {mb(r['install_bytes'])} | {mb(r['peak_rss_bytes'])} "
            f"| {median_p50(result, t):.3f} | {median_p95(result, t):.3f} |"
        )
    if lp.get("status") == "ok" and lp.get("install_bytes") and pl.get("install_bytes"):
        ratio = lp["install_bytes"] / pl["install_bytes"]
        sentence = f"libpostal with its model takes {ratio:,.0f} times the space postalite does."
        lines += ["", sentence]
    lines += ["", f"Source: {src}."]
    lines += [
        "",
        "Install size counts the package, its Python dependencies and any model data it loads. "
        "Peak memory is the parser's own process. p50 is one address at a time on one thread after "
        "a warm-up (p95: 95 of 100 addresses are faster); the medians are over every set.",
        "",
        "![Install size](bench/results/charts/install-size.svg)",
        "",
        "![Median p50 latency](bench/results/charts/latency.svg)",
        "",
        "## Accuracy",
        "",
        "Per-component F1 (micro average over house_number, road, unit, city, state, postcode, and "
        "the district in BR and IN), after light normalization; bench/README.md defines the "
        "scoring. Three kinds of set, all from the same held-out records:",
        "",
        "- **clean**: written in each country's usual layout by postalite's own formatter, the one "
        "its training data comes from. This favours postalite.",
        "- **messy**: 200 typed variants per country: lower case, no commas, abbreviations, a "
        "typo, a missing city or postcode.",
        "- **OpenCage-layout**: written by OpenCage's address-formatting templates, the "
        "formatter libpostal's training data was rendered with, instead of postalite's own. "
        "No template writes the unit, so it is left out. **This is not an "
        "independent test**: for these ten countries OpenCage's layouts mostly match postalite's, "
        f"and {share_text(overlap_share(None))} of these records have exactly the same words in "
        "the same order as their clean record, ignoring punctuation and the unit; the table below "
        "gives each country. Punctuation still differs: Spain puts a comma after the road, and "
        'Brazil writes "City - UF" where postalite\'s formatter writes "City UF", which '
        "postalite reads the same way. In 8 Brazilian records OpenStreetMap's city or district "
        'tag itself holds the state ("Bandeirantes - PR"); postalite labels that state, which '
        "the eval labels score as a miss, so its Brazil state F1 is "
        f"{label_f1(result, 'br/eval', 'state')} on the clean set and "
        f"{label_f1(result, 'br/opencage', 'state')} on this one.",
        "",
        "No set here is text typed by people, so none of them measures how postalite does on real "
        "user input; that needs a human-written set, which postalite does not have yet.",
        "",
        "| Country | OpenCage-layout records "
        "| Same words as the clean record, ignoring punctuation |",
        "|---|---|---|",
        *[
            f"| {NAMES[cc]} | {opencage_count(cc):,} | {_overlap(cc)[0]:,} "
            f"({share_text(overlap_share(cc))}) |"
            for cc in COUNTRIES
        ],
        "",
        "Source: the committed sets in [bench/data/](bench/data/), compared word for word "
        "(punctuation ignored) by `bench/report.py`.",
        "",
        "Each cell below is F1, then exact match (every label of the address right) in brackets.",
        "",
    ]
    for kind in KINDS:
        lines += [
            f"### F1 on the {KIND_NAMES[kind]} sets",
            "",
            f"![F1 on the {KIND_NAMES[kind]} sets](bench/results/charts/f1-{kind}.svg)",
            "",
            "| Country | Records | " + " | ".join(tools) + " |",
            "|---|---|" + "---|" * len(tools),
        ]
        for cc in COUNTRIES:
            name = f"{cc}/{kind}"
            records = next((s["records"] for s in result["sets"] if s["name"] == name), None)
            if records is None:
                continue
            vals = " | ".join(f1_exact(result, t, name) for t in tools)
            lines.append(f"| {NAMES[cc]} | {records:,} | {vals} |")
        lines += ["", f"Source: {src}; per-label scores and p95 in the matching .md file.", ""]
    lines += targets(result, src)
    lines += weak_spots(result, src)
    t = match["test"]
    lines += [
        "## Matching",
        "",
        f"`match` on {match['pairs']['count']:,} labelled pairs from the held-out sets "
        f"({match['pairs']['test']:,} test pairs), at the default threshold {match['threshold']}: "
        f"precision {t['precision']:.3f}, recall {t['recall']:.3f} for `same`; "
        f"{match['decisive_mismatches_called_same']} pairs with a different house number, unit, "
        "street, house name or place called `same`. Dedupe grouped "
        f"{match['dedupe']['addresses']:,} addresses in {match['dedupe']['seconds']} s. "
        f"libpostal, usaddress and deepparse have no matcher. Source: {link(mpath)}.",
        "",
        "The pairs share the clean sets' layouts and their typos are swapped letters, so these "
        "numbers are an upper bound.",
        "",
        "## Read with care",
        "",
        "- Canada is Québec only (open data for the other provinces could not be used); India has "
        "900 records from OpenStreetMap, whose labels are noisy. bench/README.md lists every set's "
        "source and limits.",
        "- The eval records are real addresses from government and open data, but the input "
        "strings are written from their components, not typed by people. No set here is "
        "human-written text.",
        "- usaddress parses US addresses only and is scored only there.",
        "",
        "## Reproduce",
        "",
        "```sh",
        "bench/setup_remote.sh         # builds libpostal and a venv with the other tools (once)",
        "make bench BENCH_ARGS='--label my-machine'",
        "python -m bench.report --compare bench/results/<your result>.json",
        "python -m bench.match_report --label my-machine",
        "python -m bench.report        # rewrites this page from the newest result files",
        "```",
        "",
        "Accuracy reproduces exactly: postalite and the eval sets are deterministic, and a test "
        "reruns postalite on every committed set and compares its scores with the result file. "
        f"Speed reproduces when every set's p50 is within a factor of {SPEED_TOLERANCE:g} of the "
        "committed one on a comparable machine (a recent laptop or desktop CPU, one thread); "
        "`--compare` checks a result of your own against the one this page names, so run it before "
        "rewriting the page. Memory is reported, not compared.",
        "",
    ]
    return "\n".join(lines)


def label_f1(result: dict[str, Any], set_name: str, label: str) -> str:
    """postalite's F1 for one label of one set, or "n/a"."""
    scored = result["tools"]["postalite"].get("sets", {}).get(set_name, {})
    f = scored.get("labels", {}).get(label, {}).get("f1")
    return "n/a" if f is None else f"{f:.3f}"


def f1_exact(result: dict[str, Any], tool: str, set_name: str) -> str:
    t = result["tools"].get(tool, {})
    scored = t.get("sets", {}).get(set_name) if t.get("status") == "ok" else None
    if scored is None:
        return ""
    return f"{scored['micro']['f1']:.3f} ({scored['exact_match']:.3f})"


def _words(text: str) -> list[str]:
    return light(text).split()


def _without(words: list[str], part: list[str]) -> list[str]:
    for i in range(len(words) - len(part) + 1):
        if part and words[i : i + len(part)] == part:
            return words[:i] + words[i + len(part) :]
    return words


@cache
def _overlap(cc: str) -> tuple[int, int]:
    """(OpenCage-layout records with the same words as their clean record, all of them)."""
    clean = {r.id: r for r in load_records(DATA / cc / "eval.jsonl")}
    same = total = 0
    for r in load_records(DATA / cc / "opencage.jsonl"):
        base = clean[r.id]
        words = _without(_words(base.input), _words(base.components.get("unit", "")))
        same += _words(r.input) == words
        total += 1
    return same, total


def opencage_count(cc: str) -> int:
    return _overlap(cc)[1]


def share_text(share: float) -> str:
    """A share as a percentage that never rounds a miss up to 100.0%."""
    tenths = int(share * 1000)
    return f"{tenths / 10:.1f}%"


def overlap_share(cc: str | None) -> float:
    """Share of OpenCage-layout records worded exactly as their clean record (all countries if
    ``cc`` is None)."""
    pairs = [_overlap(c) for c in ([cc] if cc else COUNTRIES)]
    return sum(s for s, _ in pairs) / sum(t for _, t in pairs)


def compare(committed: dict[str, Any], rerun: dict[str, Any]) -> list[str]:
    """Why ``rerun`` does not reproduce postalite's numbers in ``committed`` (empty if it does):
    accuracy must be identical, and each set's p50 within SPEED_TOLERANCE either way."""
    want = committed["tools"]["postalite"]["sets"]
    got = rerun["tools"].get("postalite", {}).get("sets", {})
    problems = []
    for name, w in want.items():
        g = got.get(name)
        if g is None:
            problems.append(f"{name}: not in the rerun")
            continue
        for key in ("records", "exact_match", "micro", "labels"):
            if g[key] != w[key]:
                problems.append(f"{name}: {key} differs")
        ratio = g["latency_ms"]["p50"] / w["latency_ms"]["p50"]
        if not 1 / SPEED_TOLERANCE <= ratio <= SPEED_TOLERANCE:
            problems.append(
                f"{name}: p50 {g['latency_ms']['p50']} ms is {ratio:.2f}x the committed"
            )
    return problems


def mean_f1(result: dict[str, Any], tool: str, kind: str) -> float:
    vals = [f1(result, tool, f"{cc}/{kind}") for cc in COUNTRIES]
    return statistics.fmean(v for v in vals if v is not None)


def readme_block(result: dict[str, Any], rpath: Path) -> str:
    """The README's benchmark summary: postalite next to libpostal, from one result file."""
    p, lp = result["tools"]["postalite"], result["tools"]["libpostal"]
    m = result["machine"]
    rows = [
        README_START,
        "| | postalite | libpostal |",
        "|---|---|---|",
        f"| Install size, with the model | {mb(p['install_bytes'])} MB "
        f"| {mb(lp['install_bytes'])} MB |",
        f"| Peak memory | {mb(p['peak_rss_bytes'])} MB | {mb(lp['peak_rss_bytes'])} MB |",
        f"| Median time per address, one thread | {median_p50(result, 'postalite'):.3f} ms "
        f"| {median_p50(result, 'libpostal'):.3f} ms |",
        f"| F1 on the clean sets, mean of the ten countries "
        f"| {mean_f1(result, 'postalite', 'eval'):.3f} "
        f"| {mean_f1(result, 'libpostal', 'eval'):.3f} |",
        f"| F1 on the messy sets (typed variants), mean of the ten countries "
        f"| {mean_f1(result, 'postalite', 'messy'):.3f} "
        f"| {mean_f1(result, 'libpostal', 'messy'):.3f} |",
        "",
        f"Measured {result['date'][:10]} on {m['cpu']}: {link(rpath)}. The test addresses are "
        "real, but their text is written from the address data in layouts close to postalite's "
        "training data, not typed by people, so these numbers favour postalite. Every country, "
        "usaddress and deepparse, the caveats and how to rerun: [BENCHMARK.md](BENCHMARK.md).",
        README_END,
    ]
    return "\n".join(rows)


def with_readme_block(readme: str, block: str) -> str:
    start, end = readme.index(README_START), readme.index(README_END) + len(README_END)
    return readme[:start] + block + readme[end:]


def charts(result: dict[str, Any]) -> dict[str, str]:
    tools = tools_run(result)
    out = {f"f1-{kind}.svg": accuracy_chart(result, kind) for kind in KINDS}
    sizes = [
        (t, result["tools"][t]["install_bytes"] / 1e6)
        for t in tools
        if result["tools"][t]["install_bytes"]
    ]
    out["install-size.svg"] = simple_chart(
        "Install size, MB (package, dependencies and model)", sizes, "MB", 1
    )
    out["latency.svg"] = simple_chart(
        "Median p50 latency, ms per address (one thread)",
        [(t, median_p50(result, t)) for t in tools],
        "ms",
        3,
    )
    return out


def render(rpath: Path, mpath: Path) -> dict[Path, str]:
    """Every output file and its text."""
    result, match = load(rpath), load(mpath)
    files = {PAGE: page(result, rpath, match, mpath)}
    readme = README.read_text(encoding="utf-8")
    files[README] = with_readme_block(readme, readme_block(result, rpath))
    for name, svg in charts(result).items():
        files[CHARTS / name] = svg
    return files


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--result", type=Path, default=None)
    ap.add_argument("--match", type=Path, default=None)
    ap.add_argument(
        "--compare",
        type=Path,
        help="check a rerun's result file against --result (default: the one BENCHMARK.md names)",
    )
    args = ap.parse_args(argv)
    if args.compare:
        rpath = args.result or committed_result()
        if rpath.resolve() == args.compare.resolve():
            print(f"{rel(rpath)} is the committed result; compare a rerun's file with it")
            return 2
        problems = compare(load(rpath), load(args.compare))
        for problem in problems:
            print(problem)
        print("reproduces" if not problems else f"does not reproduce {rel(rpath)}")
        return 1 if problems else 0
    rpath = args.result or newest("*.json", exclude="-match-")
    mpath = args.match or newest("*-match-*.json")
    for path, text in render(rpath, mpath).items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        print(f"wrote {rel(path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
