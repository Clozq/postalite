"""``postalite parse | expand | match``: addresses from arguments or a CSV, results as CSV.

    postalite parse "10 Downing St, London SW1A 2AA"
    postalite parse --csv people.csv --column address --out parsed.csv
    postalite expand --csv - < addresses.csv
    postalite match --csv pairs.csv --columns billing shipping

With a CSV, every input column is kept and the result columns are added: one per label for
``parse``, ``expansions`` (joined with ``|``) for ``expand``, ``verdict`` and ``score`` for
``match``. Without addresses or ``--csv``, the CSV is read from stdin.
"""

from __future__ import annotations

import argparse
import codecs
import csv
import io
import os
import sys
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from typing import IO, Any

import postalite

#: Result columns for ``parse``: libpostal's labels, in its order.
LABELS = (
    "house",
    "category",
    "near",
    "house_number",
    "road",
    "unit",
    "level",
    "staircase",
    "entrance",
    "po_box",
    "postcode",
    "suburb",
    "city_district",
    "city",
    "island",
    "state_district",
    "state",
    "country_region",
    "country",
    "world_region",
)


class CliError(Exception):
    """A problem with the input, reported as one line and a non-zero exit."""


def _parse(values: Sequence[str], country: str | None) -> list[str]:
    found: dict[str, list[str]] = {}
    for value, label in postalite.parse_address(values[0], country=country):
        found.setdefault(label, []).append(value)
    return [" ".join(found.get(label, [])) for label in LABELS]


def _expand(values: Sequence[str], country: str | None) -> list[str]:
    return ["|".join(postalite.expand_address(values[0]))]


def _match(values: Sequence[str], country: str | None) -> list[str]:
    r = postalite.match_addresses(values[0], values[1], country=country)
    return [r.verdict, f"{r.score:.3f}"]


COMMANDS = {
    "parse": (_parse, LABELS, 1),
    "expand": (_expand, ("expansions",), 1),
    "match": (_match, ("verdict", "score"), 2),
}


@contextmanager
def _open_in(path: str, encoding: str) -> Iterator[IO[str]]:
    """The input as text: a file, or stdin decoded the same way (not the system's encoding)."""
    if path == "-":
        if not hasattr(sys.stdin, "buffer"):  # an embedded or replaced stdin: use it as it is
            yield sys.stdin
            return
        stream = io.TextIOWrapper(sys.stdin.buffer, encoding=encoding, newline="")
        try:
            yield stream
        finally:
            stream.detach()
        return
    try:
        f = open(path, newline="", encoding=encoding)  # noqa: SIM115 - closed below
    except OSError as e:
        raise CliError(f"cannot read {path}: {e.strerror or e}") from e
    with f:
        yield f


@contextmanager
def _open_out(path: str | None) -> Iterator[IO[str]]:
    """The output as UTF-8 text: a file, or stdout (UTF-8 on every OS, Windows included)."""
    if path is None or path == "-":
        if not hasattr(sys.stdout, "buffer"):
            yield sys.stdout
            return
        sys.stdout.flush()
        stream = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", newline="")
        try:
            yield stream
        finally:
            stream.flush()
            stream.detach()
        return
    try:
        f = open(path, "w", newline="", encoding="utf-8")  # noqa: SIM115 - closed below
    except OSError as e:
        raise CliError(f"cannot write {path}: {e.strerror or e}") from e
    with f:
        yield f


def _pick_columns(header: Sequence[str], wanted: Sequence[str] | None, needed: int) -> list[str]:
    if wanted:
        missing = [c for c in wanted if c not in header]
        if missing:
            raise CliError(f"no column {missing[0]!r} in the CSV (columns: {', '.join(header)})")
        return list(wanted)
    if len(header) == needed:
        return list(header)
    flag = "--column NAME" if needed == 1 else "--columns A B"
    raise CliError(f"say which column with {flag} (columns: {', '.join(header)})")


def _same_file(a: str, b: str) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _run_csv(
    args: argparse.Namespace,
    fn: Callable[[Sequence[str], str | None], list[str]],
    result_columns: Sequence[str],
    needed: int,
    source: IO[str],
    writer: Any,
) -> None:
    reader = csv.reader(source)
    header = next(reader, None)
    if header is None:
        raise CliError("the CSV is empty")
    wanted = args.columns or ([args.column] if args.column else None)
    if wanted is not None and len(wanted) != needed:
        raise CliError(f"{args.command} needs {needed} column(s)")
    columns = _pick_columns(header, wanted, needed)
    at = [header.index(c) for c in columns]
    writer.writerow([*header, *result_columns])
    for row in reader:
        if len(row) > len(header):
            raise CliError(
                f"line {reader.line_num} has {len(row)} fields but the header has {len(header)}"
            )
        row = row + [""] * (len(header) - len(row))
        values = [row[i] for i in at]
        writer.writerow([*row, *fn(values, args.country)])


def run(args: argparse.Namespace) -> int:
    fn, result_columns, needed = COMMANDS[args.command]
    country = args.country
    try:
        codecs.lookup(args.encoding)
    except LookupError as e:
        raise CliError(f"unknown encoding {args.encoding!r}") from e
    if args.addresses and args.csv is not None:
        raise CliError("give addresses or --csv, not both")
    to_file = args.out not in (None, "-") and args.csv not in (None, "-")
    if to_file and _same_file(args.csv, args.out):
        raise CliError("--out is the input file; write the results somewhere else")
    with _open_out(args.out) as out:
        writer = csv.writer(out, lineterminator="\n")
        if args.addresses and args.csv is None:
            if len(args.addresses) % needed:
                raise CliError("match takes addresses in pairs: A B [A B ...]")
            inputs = ["input"] if needed == 1 else ["a", "b"]
            writer.writerow([*inputs, *result_columns])
            for i in range(0, len(args.addresses), needed):
                values = args.addresses[i : i + needed]
                writer.writerow([*values, *fn(values, country)])
            return 0
        source_path = args.csv or "-"
        with _open_in(source_path, args.encoding) as source:
            try:
                _run_csv(args, fn, result_columns, needed, source, writer)
            except UnicodeDecodeError as e:
                raise CliError(
                    f"{source_path} is not {args.encoding} text ({e.reason}); save it as UTF-8"
                    " or pass --encoding (for example cp1252 or latin-1)"
                ) from e
            except csv.Error as e:
                raise CliError(f"cannot read the CSV: {e}") from e
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="postalite",
        description="Parse, expand and match addresses (libpostal-compatible).",
    )
    ap.add_argument("--version", action="version", version=f"postalite {postalite.__version__}")
    sub = ap.add_subparsers(dest="command", required=True)
    helps = {
        "parse": "label each part of an address",
        "expand": "normalized forms of an address",
        "match": "are two addresses the same place?",
    }
    for name, text in helps.items():
        p = sub.add_parser(name, help=text, description=text)
        p.add_argument("addresses", nargs="*", metavar="ADDRESS", help="addresses (match: pairs)")
        p.add_argument("--csv", metavar="FILE", help="read a CSV (- for stdin)")
        if name == "match":
            p.add_argument("--columns", nargs=2, metavar=("A", "B"), help="the two columns")
            p.set_defaults(column=None)
        else:
            p.add_argument("--column", metavar="NAME", help="the address column")
            p.set_defaults(columns=None)
        if name != "expand":
            p.add_argument("--country", metavar="CC", help="ISO country code hint")
        else:
            p.set_defaults(country=None)
        p.add_argument(
            "--encoding",
            default="utf-8-sig",
            help="the CSV's text encoding (default UTF-8, with or without a BOM)",
        )
        p.add_argument("--out", metavar="FILE", help="write the CSV here (default stdout)")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except CliError as e:
        print(f"postalite: {e}", file=sys.stderr)
        return 2
    except BrokenPipeError:  # `postalite parse ... | head`: stop quietly
        devnull = os.open(os.devnull, os.O_WRONLY)
        os.dup2(devnull, sys.stdout.fileno())
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
