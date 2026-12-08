"""One runner per parser. Each turns the tool's own output into libpostal labels.

``ALL`` lists every runner; ``get(name)`` returns one. A runner whose tool is not installed reports
``available() == False`` and the benchmark skips it.
"""

from __future__ import annotations

from bench.runners.base import Runner
from bench.runners.deepparse import DeepparseRunner
from bench.runners.libpostal import LibpostalRunner
from bench.runners.postalite import PostaliteRunner
from bench.runners.usaddress import UsaddressRunner

ALL: tuple[type[Runner], ...] = (PostaliteRunner, LibpostalRunner, UsaddressRunner, DeepparseRunner)


def get(name: str) -> Runner:
    for cls in ALL:
        if cls.name == name:
            return cls()
    raise KeyError(f"no runner named {name!r}; known: {[c.name for c in ALL]}")
