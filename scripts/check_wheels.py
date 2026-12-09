"""Checks built packages: each wheel at most 60 MB, abi3 for Python 3.9+, with the extension,
the type information, the compat layer and the CLI inside, and nothing from bench/ or training/.

    python scripts/check_wheels.py dist [--expect manylinux_x86_64 macosx win_amd64 ...]

``--expect`` names platform-tag fragments that must each match one wheel (a full local build).
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path

MAX_BYTES = 60 * 1024 * 1024
REQUIRED = (
    "postalite/__init__.py",
    "postalite/py.typed",
    "postalite/_core.pyi",
    "postalite/cli.py",
    "postalite/compat/expand.py",
    "postalite/compat/parser.py",
)
FORBIDDEN = ("bench/", "training/", "tests/")


def problems(wheel: Path) -> list[str]:
    found: list[str] = []
    size = wheel.stat().st_size
    if size > MAX_BYTES:
        found.append(f"{size / 2**20:.1f} MB is over 60 MB")
    if "-cp39-abi3-" not in wheel.name:
        found.append("not an abi3 wheel for Python 3.9+")
    with zipfile.ZipFile(wheel) as z:
        names = z.namelist()
    found += [f"missing {n}" for n in REQUIRED if n not in names]
    if not any(n.startswith("postalite/_core.") and not n.endswith(".pyi") for n in names):
        found.append("missing the compiled extension")
    found += [f"ships {n}" for n in names if n.startswith(FORBIDDEN)]
    entry = [n for n in names if n.endswith(".dist-info/entry_points.txt")]
    if not entry:
        found.append("no console script")
    return found


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--expect", nargs="*", default=[], help="platform tags that must be present")
    args = ap.parse_args(argv)
    wheels = sorted(args.folder.glob("*.whl"))
    if not wheels:
        print(f"no wheels in {args.folder}", file=sys.stderr)
        return 1
    failed = False
    for wheel in wheels:
        bad = problems(wheel)
        status = "; ".join(bad) if bad else "ok"
        print(f"{wheel.name}: {wheel.stat().st_size / 2**20:.1f} MB, {status}")
        failed |= bool(bad)
    for tag in args.expect:
        if not any(tag in w.name for w in wheels):
            print(f"no wheel for {tag}", file=sys.stderr)
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
