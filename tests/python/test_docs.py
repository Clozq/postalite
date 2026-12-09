"""F11 T5 and T6: the migration guide covers every pypostal and node-postal function, and the API
reference covers every public name of every package."""

from __future__ import annotations

import importlib
import inspect
import pkgutil
import re
from pathlib import Path

import postalite
import postalite.compat.expand
import pytest
from postalite.cli import build_parser

ROOT = Path(__file__).resolve().parents[2]
API = (ROOT / "docs" / "api.md").read_text(encoding="utf-8")
MIGRATING = (ROOT / "docs" / "migrating-from-libpostal.md").read_text(encoding="utf-8")

# Every public function of pypostal 1.1 (postal 1.1.11), by module, as listed by introspecting the
# installed package (the test below repeats that where pypostal is installed).
PYPOSTAL = {
    "parser": ["parse_address"],
    "expand": ["expand_address", "expand_address_root"],
    "normalize": ["normalize_string", "normalized_tokens", "remove_parens"],
    "tokenize": ["tokenize"],
    "near_dupe": ["near_dupe_hashes", "name_hashes"],
    "dedupe": [
        "is_floor_duplicate",
        "is_house_number_duplicate",
        "is_name_duplicate",
        "is_name_duplicate_fuzzy",
        "is_po_box_duplicate",
        "is_postal_code_duplicate",
        "is_street_duplicate",
        "is_street_duplicate_fuzzy",
        "is_toponym_duplicate",
        "is_unit_duplicate",
        "place_languages",
    ],
}
HELPERS = {"safe_decode", "safe_encode"}  # encoding helpers re-exported by several modules
NODE_POSTAL = ["parser.parse_address", "expand.expand_address"]


def test_migration_guide_covers_every_pypostal_function() -> None:
    for module, names in PYPOSTAL.items():
        for name in names:
            assert f"`postal.{module}.{name}(" in MIGRATING, f"postal.{module}.{name}"
    for helper in HELPERS:
        assert helper in MIGRATING


def test_migration_guide_covers_node_postal() -> None:
    for name in NODE_POSTAL:
        assert f"`postal.{name}(" in MIGRATING, name


def test_pinned_list_matches_installed_pypostal() -> None:
    postal = pytest.importorskip("postal")
    found: dict[str, list[str]] = {}
    for info in pkgutil.iter_modules(postal.__path__):
        if info.name.startswith("_") or info.name in {"utils", "token_types"}:
            continue
        mod = importlib.import_module(f"postal.{info.name}")
        names = [
            n
            for n, obj in vars(mod).items()
            if not n.startswith("_")
            and callable(obj)
            and not inspect.isclass(obj)
            and getattr(obj, "__module__", "").startswith("postal")
            and n not in HELPERS
        ]
        if names:
            found[info.name] = sorted(names)
    assert found == {k: sorted(v) for k, v in PYPOSTAL.items()}


def test_api_reference_covers_python() -> None:
    for name in postalite.__all__:
        assert f"`{name}" in API, name
    assert "MatchResult" in API and "postalite.compat" in API
    for name in ("IGNORED_OPTIONS", "ADDRESS_"):
        assert name in API
    assert all(
        n.startswith("ADDRESS_") or n == "IGNORED_OPTIONS" or n == "expand_address"
        for n in postalite.compat.expand.__all__
    )


def test_api_reference_covers_the_command_line() -> None:
    parser = build_parser()
    sub = next(a for a in parser._actions if a.dest == "command")  # noqa: SLF001
    choices = sub.choices
    assert isinstance(choices, dict)
    for name, p in choices.items():
        assert f"postalite {name}" in API, name
        for action in p._actions:  # noqa: SLF001
            for flag in action.option_strings:
                if flag not in ("-h", "--help"):
                    assert flag in API, f"{name} {flag}"


def _exports(dts: Path) -> set[str]:
    return set(re.findall(r"export (?:declare )?function (\w+)", dts.read_text(encoding="utf-8")))


def test_api_reference_covers_node_and_wasm() -> None:
    node = ROOT / "bindings" / "node"
    for dts in (node / "main.d.ts", node / "wasm" / "index.d.ts"):
        names = _exports(dts)
        assert names, dts
        for name in names:
            assert f"`{name}(" in API, f"{dts.name}: {name}"
