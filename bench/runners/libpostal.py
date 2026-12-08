"""libpostal through its Python binding ``postal``. Labels are already libpostal's."""

from __future__ import annotations

import importlib.metadata as md
import importlib.util
from typing import Any

from bench.runners.base import Pair, Runner, dir_bytes, dist_bytes, dist_closure, required_dirs


def map_libpostal(output: list[tuple[str, str]]) -> list[Pair]:
    """``postal.parser.parse_address`` already returns (value, label) in libpostal's labels."""
    return [(value, label) for value, label in output if value.strip()]


class LibpostalRunner(Runner):
    """``BENCH_LIBPOSTAL_PREFIX`` and ``BENCH_LIBPOSTAL_DATA`` locate the C library and model."""

    name = "libpostal"

    def __init__(self) -> None:
        self._parse: Any = None

    def available(self) -> bool:
        return importlib.util.find_spec("postal") is not None

    def version(self) -> str:
        return f"postal {md.version('postal')} (libpostal 1.1, commit 25099c5)"

    def install_bytes(self) -> int | None:
        dirs = required_dirs("BENCH_LIBPOSTAL_PREFIX", "BENCH_LIBPOSTAL_DATA")
        if dirs is None:
            return None
        return dist_bytes(dist_closure("postal")) + sum(dir_bytes(d) for d in dirs)

    def setup(self) -> None:
        from postal.parser import parse_address  # type: ignore[import-not-found,unused-ignore]

        self._parse = parse_address
        self._parse("warm up 1 main st")

    def parse(self, text: str) -> list[Pair]:
        if self._parse is None:
            self.setup()
        return map_libpostal(self._parse(text))
