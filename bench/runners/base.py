"""The runner contract and helpers shared by every runner."""

from __future__ import annotations

import importlib.metadata as md
import os
import re
from abc import ABC, abstractmethod
from collections.abc import Iterable, Mapping
from pathlib import Path

Pair = tuple[str, str]  # (value, libpostal label)


class Runner(ABC):
    """A parser under test. ``countries`` is None when the tool claims every country."""

    name: str = ""
    countries: frozenset[str] | None = None

    @abstractmethod
    def available(self) -> bool:
        """True when the tool can be imported here."""

    @abstractmethod
    def version(self) -> str: ...

    @abstractmethod
    def install_bytes(self) -> int | None:
        """Bytes on disk for the tool, its Python dependencies and any model data it loads.

        None when the model data cannot be located, so a partial size is never reported.
        """

    def setup(self) -> None:  # noqa: B027 - optional hook
        """Load models once, before timing starts."""

    @abstractmethod
    def parse(self, text: str) -> list[Pair]:
        """Parse one address into (value, libpostal label) pairs."""

    def supports(self, country: str) -> bool:
        return self.countries is None or country.upper() in self.countries


def map_tags(tokens: Iterable[tuple[str | None, str]], table: Mapping[str, str]) -> list[Pair]:
    """Map token-level (token, tag) output to (value, label) pairs; unmapped tags and empty
    tokens are dropped.

    Neighbouring tokens that map to the same label become one value.
    """
    out: list[Pair] = []
    for token, tag in tokens:
        label = table.get(tag)
        value = (token or "").strip().strip(",;")
        if label is None or not value:
            continue
        if out and out[-1][1] == label:
            out[-1] = (f"{out[-1][0]} {value}", label)
        else:
            out.append((value, label))
    return out


def components(pairs: Iterable[Pair]) -> dict[str, str]:
    """One value per label: repeated labels are joined with a space, in order."""
    out: dict[str, str] = {}
    for value, label in pairs:
        out[label] = f"{out[label]} {value}" if label in out else value
    return out


_REQ_NAME = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")


def dist_closure(name: str) -> set[str]:
    """The installed distribution and everything it requires (markers and extras ignored)."""
    seen: set[str] = set()
    todo = [name]
    while todo:
        current = todo.pop()
        key = current.lower().replace("_", "-")
        if key in seen:
            continue
        try:
            requires = md.requires(current) or []
        except md.PackageNotFoundError:
            continue
        seen.add(key)
        for req in requires:
            if "extra ==" in req:
                continue
            match = _REQ_NAME.match(req)
            if match:
                todo.append(match.group(1))
    return seen


def dist_bytes(names: Iterable[str]) -> int:
    total = 0
    for name in names:
        try:
            files = md.files(name) or []
        except md.PackageNotFoundError:
            continue
        for f in files:
            path = Path(str(f.locate()))
            if path.is_file():
                total += path.stat().st_size
    return total


def dir_bytes(path: Path | None) -> int:
    if path is None or not path.is_dir():
        return 0
    total = 0
    for root, _dirs, files in os.walk(path):
        for f in files:
            p = Path(root) / f
            if p.is_file() and not p.is_symlink():
                total += p.stat().st_size
    return total


def required_dirs(*variables: str) -> list[Path] | None:
    """The folders named by these environment variables, or None if any is unset or missing."""
    paths = [env_path(v) for v in variables]
    if any(p is None or not p.is_dir() for p in paths):
        return None
    return [p for p in paths if p is not None]


def env_path(var: str) -> Path | None:
    value = os.environ.get(var)
    return Path(value).expanduser() if value else None
