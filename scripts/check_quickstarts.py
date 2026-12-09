"""Run the Python code blocks of the README and the API reference as written, checking results.

A comment right after an expression (on its line or the lines below) that reads as a Python literal
is that expression's expected value, and must equal it; any other comment is prose. A file's blocks
run in order in one namespace, with whatever postalite is installed: run it from a fresh environment
that has only the built package to test the quickstarts as a new user would.

    python scripts/check_quickstarts.py [FILE ...]      # default: README.md docs/api.md
"""

from __future__ import annotations

import ast
import io
import re
import sys
import tokenize
from collections.abc import Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FILES = (ROOT / "README.md", ROOT / "docs" / "api.md")
FENCE = re.compile(r"^```python\n(.*?)^```", re.S | re.M)


def blocks(text: str) -> list[str]:
    """Every fenced ```python block in a markdown text."""
    return FENCE.findall(text)


def _comments(code: str) -> dict[int, str]:
    out: dict[int, str] = {}
    for tok in tokenize.generate_tokens(io.StringIO(code).readline):
        if tok.type == tokenize.COMMENT:
            out[tok.start[0]] = tok.string.lstrip("#").strip()
    return out


def _expected(code_lines: list[str], comments: dict[int, str], end: int) -> str | None:
    """The comment text after the statement ending on line ``end``, if it reads as a literal."""
    parts = [comments[end]] if end in comments else []
    line = end + 1
    while line <= len(code_lines) and code_lines[line - 1].lstrip().startswith("#"):
        parts.append(comments.get(line, ""))
        line += 1
    text = " ".join(parts).strip()
    if not text:
        return None
    try:
        ast.literal_eval(text)
    except (ValueError, SyntaxError):
        return None
    return text


def run_block(code: str, where: str, namespace: dict[str, object] | None = None) -> int:
    """Run one block; return how many shown results were checked. Raises on a mismatch.

    Blocks of one file share ``namespace``, as a reader runs them in order.
    """
    tree = ast.parse(code)
    comments = _comments(code)
    lines = code.splitlines()
    if namespace is None:
        namespace = {"__name__": "__quickstart__"}
    checked = 0
    for stmt in tree.body:
        end = stmt.end_lineno or stmt.lineno
        if isinstance(stmt, ast.Expr):
            value = eval(compile(ast.Expression(stmt.value), where, "eval"), namespace)  # noqa: S307
            want = _expected(lines, comments, end)
            if want is not None:
                if value != ast.literal_eval(want):
                    raise AssertionError(f"{where}:{stmt.lineno}: got {value!r}, shown {want}")
                checked += 1
        else:
            module = ast.Module(body=[stmt], type_ignores=[])
            exec(compile(module, where, "exec"), namespace)  # noqa: S102
    return checked


def check_files(paths: Sequence[Path]) -> int:
    """Run every block of every file; return the number of checked results."""
    total = 0
    for path in paths:
        namespace: dict[str, object] = {"__name__": "__quickstart__"}
        for i, code in enumerate(blocks(path.read_text(encoding="utf-8")), 1):
            total += run_block(code, f"{path.name} python block {i}", namespace)
    return total


def main(argv: Sequence[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else list(argv)
    paths = [Path(a) for a in args] or list(DEFAULT_FILES)
    try:
        checked = check_files(paths)
    except Exception as exc:  # noqa: BLE001 - report any failure in one line
        print(f"quickstart failed: {exc}", file=sys.stderr)
        return 1
    print(f"quickstarts OK: {checked} shown results checked in {len(paths)} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
