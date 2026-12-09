"""The postalite command (F09): arguments or CSV in, CSV out, one-line errors."""

from __future__ import annotations

import csv
import io
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

import pytest
from postalite.cli import LABELS, main

ADDRESSES = [
    "123 Main St, Springfield, IL 62704",
    "10 Downing Street, London, SW1A 2AA",
    "Hauptstraße 5, 10115 Berlin",
    "12 rue de la Paix, 75002 Paris",
    "Unit 3, 45 George St, Sydney NSW 2000",
]


def rows(text: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(text)))


def test_parse_an_argument(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["parse", "123 Main St, Springfield, IL 62704"]) == 0
    (row,) = rows(capsys.readouterr().out)
    assert row["input"] == "123 Main St, Springfield, IL 62704"
    assert (row["house_number"], row["road"], row["postcode"]) == ("123", "main st", "62704")
    assert list(row) == ["input", *LABELS]


def test_expand_and_match_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["expand", "123 Main St"]) == 0
    (row,) = rows(capsys.readouterr().out)
    assert "123 main street" in row["expansions"].split("|")
    a, b = "123 Main St, Springfield, IL 62704", "123 main street springfield il 62704"
    assert main(["match", a, b, a, "125 Main St, Springfield, IL 62704"]) == 0
    same, different = rows(capsys.readouterr().out)
    assert (same["verdict"], different["verdict"]) == ("same", "different")
    assert 0.0 <= float(same["score"]) <= 1.0


def test_csv_keeps_input_columns(tmp_path: Path) -> None:
    src, out = tmp_path / "in.csv", tmp_path / "out.csv"
    src.write_text("id,address\n1,123 Main St\n2,\n", encoding="utf-8")
    assert main(["parse", "--csv", str(src), "--column", "address", "--out", str(out)]) == 0
    first, empty = rows(out.read_text(encoding="utf-8"))
    assert (first["id"], first["house_number"]) == ("1", "123")
    assert empty["id"] == "2" and all(empty[label] == "" for label in LABELS)


def test_a_single_column_needs_no_flag(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = tmp_path / "in.csv"
    src.write_text("﻿address\n123 Main St\n", encoding="utf-8")  # Excel's BOM is dropped
    assert main(["expand", "--csv", str(src)]) == 0
    (row,) = rows(capsys.readouterr().out)
    assert row["address"] == "123 Main St"


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["parse", "--csv", "IN", "--column", "nope"], "no column 'nope'"),
        (["parse", "--csv", "IN"], "say which column with --column"),
        (["match", "--csv", "IN"], "say which column with --columns"),
        (["parse", "--csv", "MISSING"], "cannot read"),
        (["match", "only one"], "pairs"),
        (["parse", "--csv", "IN", "--encoding", "nope"], "unknown encoding 'nope'"),
        (["parse", "123 Main St", "--csv", "IN"], "not both"),
    ],
)
def test_errors_are_one_line(
    argv: list[str], message: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    src = tmp_path / "in.csv"
    src.write_text("id,address,city\n1,123 Main St,Springfield\n", encoding="utf-8")
    argv = [
        str(src) if a == "IN" else str(tmp_path / "missing.csv") if a == "MISSING" else a
        for a in argv
    ]
    assert main(argv) == 2
    err = capsys.readouterr().err
    assert message in err and err.count("\n") == 1 and err.startswith("postalite: ")


def test_ten_thousand_rows(tmp_path: Path) -> None:
    src = tmp_path / "in.csv"
    with src.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["id", "a", "b"])
        for i in range(10_000):
            a = ADDRESSES[i % len(ADDRESSES)]
            w.writerow([i, a, a.lower().replace(",", "")])
    start = time.perf_counter()
    for argv in (
        ["parse", "--column", "a"],
        ["expand", "--column", "a"],
        ["match", "--columns", "a", "b"],
    ):
        out = tmp_path / f"{argv[0]}.csv"
        assert main([*argv, "--csv", str(src), "--out", str(out)]) == 0
        got = rows(out.read_text(encoding="utf-8"))
        assert len(got) == 10_000 and got[-1]["id"] == "9999"
    assert time.perf_counter() - start < 60


def test_module_entry_point_and_stdin() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "postalite", "parse"],
        input='address\n"10 Downing Street, London, SW1A 2AA"\n',
        capture_output=True,
        text=True,
        check=True,
    )
    (row,) = rows(done.stdout)
    assert row["postcode"] == "sw1a 2aa"


def run_cli(
    args: list[str], data: bytes, env: dict[str, str] | None = None
) -> tuple[int, str, str]:
    done = subprocess.run(
        [sys.executable, "-m", "postalite", *args],
        input=data,
        capture_output=True,
        env={**os.environ, **(env or {})},
        check=False,
    )
    return done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8")


def test_stdin_with_a_bom_and_utf8_stdout_whatever_the_locale() -> None:
    data = "﻿address\n東京都千代田区1-1\n".encode()
    code, out, err = run_cli(["parse", "--column", "address"], data, {"PYTHONIOENCODING": "cp1252"})
    assert code == 0, err
    assert rows(out)[0]["address"] == "東京都千代田区1-1"


def test_a_latin1_csv_says_so_in_one_line(tmp_path: Path) -> None:
    src = tmp_path / "in.csv"
    src.write_bytes(b'address\n"12 Rue de la Paix, Montr\xe9al"\n')
    code, _, err = run_cli(["expand", "--csv", str(src)], b"")
    assert code == 2 and err.count("\n") == 1 and "--encoding" in err, err
    code, out, err = run_cli(["expand", "--csv", str(src), "--encoding", "latin-1"], b"")
    assert code == 0, err
    assert rows(out)[0]["address"] == "12 Rue de la Paix, Montréal"


def test_out_cannot_overwrite_the_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = tmp_path / "in.csv"
    src.write_text("address\n123 Main St\n", encoding="utf-8")
    assert main(["parse", "--csv", str(src), "--out", str(src)]) == 2
    assert "--out is the input file" in capsys.readouterr().err
    assert src.read_text(encoding="utf-8") == "address\n123 Main St\n"


def test_ragged_rows(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    src = tmp_path / "in.csv"
    src.write_text("id,address\n1\n2,123 Main St,extra\n", encoding="utf-8")
    assert main(["parse", "--csv", str(src), "--column", "address"]) == 2
    out, err = capsys.readouterr()
    assert "line 3 has 3 fields but the header has 2" in err
    assert rows(out)[0]["id"] == "1"  # a short row is padded


@pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX shell and head")
def test_closed_pipe_is_quiet(tmp_path: Path) -> None:
    src = tmp_path / "in.csv"
    src.write_text("address\n" + "123 Main St\n" * 20_000, encoding="utf-8")
    cmd = f"{shlex.quote(sys.executable)} -m postalite expand --csv {shlex.quote(str(src))}"
    script = f"{cmd} | head -1"
    done = subprocess.run(script, shell=True, capture_output=True, text=True, check=False)
    assert done.stdout.startswith("address,expansions") and done.stderr == "", done.stderr
