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
    for name in ("install-size", "latency", "f1-eval", "f1-messy", "f1-opencage"):
        assert f"bench/results/charts/{name}.svg" in page


def test_compare_needs_identical_accuracy_and_speed_within_the_tolerance() -> None:
    import copy

    from bench.report import SPEED_TOLERANCE, compare, load

    committed = load(newest("*.json", exclude="-match-"))
    assert compare(committed, committed) == []
    slower = copy.deepcopy(committed)
    name = next(iter(slower["tools"]["postalite"]["sets"]))
    slower["tools"]["postalite"]["sets"][name]["latency_ms"]["p50"] *= SPEED_TOLERANCE * 1.5
    assert any("p50" in p for p in compare(committed, slower))
    wrong = copy.deepcopy(committed)
    wrong["tools"]["postalite"]["sets"][name]["exact_match"] -= 0.01
    assert compare(committed, wrong) == [f"{name}: exact_match differs"]


def test_page_says_the_opencage_sets_are_not_independent() -> None:
    page = PAGE.read_text(encoding="utf-8")
    assert "This is not an independent test" in page
    assert "independent sets" not in page
    assert "No set here is text typed by people" in page
