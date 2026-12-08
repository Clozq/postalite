"""T3: the eval/train split is stable, and every committed eval record sits in the eval bucket."""

from __future__ import annotations

from pathlib import Path

import pytest

from bench.evalset import LABELS, load, parse_record
from bench.split import bucket, bucket_number

ROOT = Path(__file__).resolve().parents[2]
EVAL_FILES = sorted((ROOT / "bench" / "data").glob("*/*.jsonl"))

# Fixed ids and the buckets md5 gives them; a change here means every split ever made moves.
KNOWN = {"id18": 0, "id77": 0, "a": 77, "overture:abc": 86, "osm:node/1": 67}


def test_bucket_numbers_are_stable() -> None:
    assert {k: bucket_number(k) for k in KNOWN} == KNOWN


def test_bucket_zero_is_eval() -> None:
    assert bucket("id18") == "eval"
    assert bucket("a") == "train"


def test_eval_share_is_one_in_a_hundred() -> None:
    share = sum(bucket(f"id{i}") == "eval" for i in range(20_000)) / 20_000
    assert 0.008 < share < 0.012


def test_empty_id_is_rejected() -> None:
    with pytest.raises(ValueError):
        bucket("")


def test_unknown_label_is_rejected() -> None:
    line = (
        '{"id":"x","country":"US","input":"1 A St","components":{"street":"A St"},'
        '"source":"s","licence":"l"}'
    )
    with pytest.raises(ValueError, match="unknown labels"):
        parse_record(line)


def test_eval_files_exist() -> None:
    assert {p.parent.name for p in EVAL_FILES} >= {"us", "gb"}


@pytest.mark.parametrize("path", EVAL_FILES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_committed_records_are_eval_only(path: Path) -> None:
    """The leakage test: a record in a committed set whose id hashes to train fails the build."""
    leaked = [r.id for r in load(path) if bucket(r.id) != "eval"]
    assert leaked == []


@pytest.mark.parametrize("path", EVAL_FILES, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_committed_records_are_well_formed(path: Path) -> None:
    records = list(load(path))
    assert records
    assert len({r.id for r in records}) == len(records)
    for r in records:
        assert r.country == path.parent.name.upper()
        assert r.components and set(r.components) <= set(LABELS)
        assert r.licence and r.source
