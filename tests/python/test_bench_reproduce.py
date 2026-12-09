"""F11 T3 (R-8): rerunning postalite on every committed eval set gives exactly the accuracy the
newest result file reports (speed and memory are the machine's, so they are not compared)."""

from __future__ import annotations

from bench.report import load, newest
from bench.run import DEFAULT_SETS, SEED, run_tool, set_name
from bench.runners.postalite import PostaliteRunner


def test_postalite_accuracy_reproduces_exactly() -> None:
    committed = load(newest("*.json", exclude="-match-"))["tools"]["postalite"]["sets"]
    assert {set_name(p) for p in DEFAULT_SETS} == set(committed), "result file is not the full run"
    rerun = run_tool(PostaliteRunner(), DEFAULT_SETS, limit=None, seed=SEED)
    for name, want in committed.items():
        got = rerun[name]
        assert got["records"] == want["records"], name
        assert got["exact_match"] == want["exact_match"], name
        assert got["micro"] == want["micro"], name
        assert got["labels"] == want["labels"], name
