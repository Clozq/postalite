"""Smoke test for an installed postalite: parse, expand, match, dedupe, compat and the CLI module.

Run with the Python that has postalite installed (no repo needed): ``python scripts/smoke.py``.
"""

from __future__ import annotations

import subprocess
import sys

import postalite
from postalite.compat.expand import expand_address
from postalite.compat.parser import parse_address


def main() -> int:
    parsed = dict(
        (label, value)
        for value, label in postalite.parse_address("123 Main St, Springfield, IL 62704")
    )
    assert parsed["house_number"] == "123" and parsed["postcode"] == "62704", parsed
    assert "123 main street" in postalite.expand_address("123 Main St")
    a, b = "123 Main St, Springfield, IL 62704", "123 main street springfield il 62704"
    assert postalite.match(a, b).verdict == "same"
    assert postalite.dedupe([a, b, "9 Elm Rd, Leeds LS1 4AP"]) == [[0, 1], [2]]
    assert parse_address("10 Downing Street, London SW1A 2AA")
    assert expand_address("10 Downing St", latin_ascii=False)
    out = subprocess.run(
        [sys.executable, "-m", "postalite", "parse", "Hauptstraße 5, 10115 Berlin"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "10115" in out, out
    print(
        f"postalite {postalite.__version__} OK on {sys.platform}, Python {sys.version.split()[0]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
