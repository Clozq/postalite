"""F11 T1: BENCHMARK.md and its charts are exactly what the report generator writes from the
committed result files, so every number on the page traces to one of them."""

from __future__ import annotations

from bench.report import PAGE, ROOT, newest, render


def test_page_and_charts_match_the_committed_results() -> None:
    files = render(newest("*.json", exclude="-match-"), newest("*-match-*.json"))
    assert PAGE in files and len(files) >= 6
    for path, text in files.items():
        assert path.exists(), f"{path.relative_to(ROOT)} missing: run python -m bench.report"
        committed = path.read_text(encoding="utf-8")
        assert committed == text, f"{path.relative_to(ROOT)} is stale: run python -m bench.report"


def test_page_names_its_sources() -> None:
    page = PAGE.read_text(encoding="utf-8")
    rpath, mpath = newest("*.json", exclude="-match-"), newest("*-match-*.json")
    assert rpath.relative_to(ROOT).as_posix() in page
    assert mpath.relative_to(ROOT).as_posix() in page
    for name in ("install-size", "latency", "f1-eval", "f1-messy", "f1-independent"):
        assert f"bench/results/charts/{name}.svg" in page
