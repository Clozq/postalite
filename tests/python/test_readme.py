"""F11 T2 and T4: the README's numbers come from the result file it links to, and its Python
quickstarts (and the API reference's examples) run as written with the shown results."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

from bench.report import README, README_END, README_START, newest, readme_block

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "check_quickstarts", ROOT / "scripts" / "check_quickstarts.py"
)
assert _spec and _spec.loader
quickstarts = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(quickstarts)


def test_readme_numbers_come_from_the_linked_result_file() -> None:
    rpath = newest("*.json", exclude="-match-")
    readme = README.read_text(encoding="utf-8")
    block = readme[readme.index(README_START) : readme.index(README_END) + len(README_END)]
    assert block == readme_block(json.loads(rpath.read_text(encoding="utf-8")), rpath)
    assert rpath.relative_to(ROOT).as_posix() in block


def test_python_quickstarts_run_as_written() -> None:
    readme_blocks = quickstarts.blocks(README.read_text(encoding="utf-8"))
    assert len(readme_blocks) >= 2
    checked = quickstarts.check_files(list(quickstarts.DEFAULT_FILES))
    assert checked >= 10


def test_a_wrong_shown_result_fails() -> None:
    code = 'import postalite\npostalite.expand_address("1 Main St")\n# ["nope"]\n'
    try:
        quickstarts.run_block(code, "test")
    except AssertionError:
        return
    raise AssertionError("a wrong shown result passed")


def test_prose_comments_are_not_checked() -> None:
    assert quickstarts.run_block("x = 1\nx  # the answer\n", "test") == 0
