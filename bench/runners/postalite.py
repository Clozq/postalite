"""postalite itself. Its parser arrives in F06; until then the runner reports itself unavailable."""

from __future__ import annotations

from typing import Any

from bench.runners.base import Pair, Runner, dist_bytes, dist_closure


class PostaliteRunner(Runner):
    name = "postalite"

    def __init__(self) -> None:
        self._parse: Any = None

    def available(self) -> bool:
        try:
            import postalite
        except ImportError:
            return False
        return hasattr(postalite, "parse_address")

    def version(self) -> str:
        import postalite

        return f"postalite {postalite.__version__}"

    def install_bytes(self) -> int:
        return dist_bytes(dist_closure("postalite"))

    def setup(self) -> None:
        import postalite

        self._parse = postalite.parse_address  # type: ignore[attr-defined,unused-ignore]

    def parse(self, text: str) -> list[Pair]:
        if self._parse is None:
            self.setup()
        return [(str(v), str(k)) for v, k in self._parse(text)]
