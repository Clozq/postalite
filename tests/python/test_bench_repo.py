"""The benchmark's files: licences, packaging, and the documented label maps (AC2)."""

from __future__ import annotations

from pathlib import Path

from bench.runners.deepparse import DEEPPARSE_LABELS
from bench.runners.usaddress import USADDRESS_LABELS


def test_bench_never_ships_in_a_package(root: Path) -> None:
    text = (root / "pyproject.toml").read_text(encoding="utf-8")
    maturin = text.split("[tool.maturin]", 1)[1].split("\n[", 1)[0]
    assert 'exclude = ["bench/**", "training/**"]' in maturin


def test_gb_data_carries_the_odbl(root: Path) -> None:
    text = (root / "bench" / "data" / "gb" / "LICENSE.md").read_text(encoding="utf-8")
    assert "© OpenStreetMap contributors" in text
    assert "Open Database License 1.0" in text


def test_us_data_names_its_sources(root: Path) -> None:
    text = (root / "bench" / "data" / "us" / "LICENSE.md").read_text(encoding="utf-8")
    for name in ("Overture Maps Foundation", "National Address Database", "OpenAddresses"):
        assert name in text


def test_notice_lists_the_eval_sets_with_dates(root: Path) -> None:
    notice = (root / "NOTICE").read_text(encoding="utf-8")
    assert "bench/data/" in notice
    assert "2026-11-18.0" in notice and "2026-12-07" in notice


def test_overture_is_credited(root: Path) -> None:
    assert "Overture Maps Foundation" in (root / "NOTICE").read_text(encoding="utf-8")
    assert "Overture Maps Foundation" in (root / "DATA_LICENSES.md").read_text(encoding="utf-8")


def test_readme_documents_every_label_map(root: Path) -> None:
    readme = (root / "bench" / "README.md").read_text(encoding="utf-8")
    for tag in [*USADDRESS_LABELS, *DEEPPARSE_LABELS]:
        assert tag in readme, tag


def test_bench_requirements_are_pinned(root: Path) -> None:
    lines = (root / "bench" / "requirements.txt").read_text(encoding="utf-8").splitlines()
    reqs = [line for line in lines if line and not line.startswith("#")]
    assert reqs and all("==" in line for line in reqs)


def test_no_nad_rows_from_flagged_states(root: Path) -> None:
    from bench.build.messy import US_STATES
    from bench.build.us_overture import NAD_EXCLUDED_STATES
    from bench.evalset import load

    codes = {name.upper(): code for code, name in US_STATES.items()}
    for name in ("eval.jsonl", "messy.jsonl"):
        for r in load(root / "bench" / "data" / "us" / name):
            state = r.components.get("state", "").upper()
            if r.source.startswith("NAD"):
                assert codes.get(state, state) not in NAD_EXCLUDED_STATES, r.id


def test_every_launch_country_has_eval_sets_and_a_licence(root: Path) -> None:
    """F07: each launch country has eval and messy sets, and credits its sources."""
    from bench.evalset import load

    credits = {
        "ca": "Québec",
        "au": "Geoscape Australia",
        "de": "Datenlizenz Deutschland",
        "fr": "Base Adresse Nationale",
        "es": "scne.es",
        "it": "ANNCSU",
        "br": "© OpenStreetMap contributors",
        "in": "© OpenStreetMap contributors",
    }
    for cc, credit in credits.items():
        folder = root / "bench" / "data" / cc
        assert credit in (folder / "LICENSE.md").read_text(encoding="utf-8"), cc
        evals = list(load(folder / "eval.jsonl"))
        # IN is short of the spec's 2,000: OSM has 951 complete Indian addresses in the eval bucket.
        assert len(evals) == (900 if cc == "in" else 2000), cc
        assert len(list(load(folder / "messy.jsonl"))) == 200, cc
        assert {r.country for r in evals} == {cc.upper()}, cc
    for cc in ("br", "in"):  # districts are labelled where the source has one
        evals = list(load(root / "bench" / "data" / cc / "eval.jsonl"))
        assert sum("suburb" in r.components for r in evals) > 0, cc
    au = " ".join(
        (root / "bench" / "data" / "au" / "LICENSE.md").read_text(encoding="utf-8").split()
    )
    assert "for the sending of mail unless" in au and "clause 2(a)(2)" in au
