"""F11 T7: the independent sets come from held-out records only, written by OpenCage's templates,
with every label findable in the text; the committed files rebuild exactly."""

from __future__ import annotations

from pathlib import Path

from bench.evalset import load
from bench.independent import SOURCE_NOTE, build
from bench.opencage import TEMPLATES, apply_replace, render
from bench.render import check_render
from bench.split import bucket

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "bench" / "data"
COUNTRIES = ("au", "br", "ca", "de", "es", "fr", "gb", "in", "it", "us")


def test_templates_are_committed_with_their_licence() -> None:
    assert TEMPLATES.exists()
    licence = (TEMPLATES.parent / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in licence and "Opencage GmbH" in licence


def test_layouts_follow_the_country_templates() -> None:
    us = {"house_number": "12", "road": "Main St", "city": "Ames", "state": "IA"}
    us["postcode"] = "50010"
    assert render(us, "US")[0] == "12 Main St, Ames, IA 50010"
    de = {"road": "Hauptstraße", "house_number": "5", "postcode": "10115", "city": "Berlin"}
    assert render(de, "DE")[0] == "Hauptstraße 5, 10115 Berlin"
    br = {
        "road": "Rua Acaraú",
        "house_number": "80",
        "suburb": "Meireles",
        "city": "Fortaleza",
        "postcode": "60160180",
    }
    text, shown = render(br, "BR")
    assert text == "Rua Acaraú, 80, Meireles, Fortaleza, 60160-180"  # no state: no dangling "-"
    assert shown["postcode"] == "60160-180"  # the postformat rule's form, as written
    es = {"road": "Calle Fraig", "house_number": "28", "postcode": "08800", "city": "Vilanova"}
    assert render(es, "ES")[0] == "Calle Fraig, 28, 08800 Vilanova"


def test_values_no_template_writes_are_dropped() -> None:
    text, shown = render({"house_number": "3", "road": "High St", "unit": "4"}, "GB")
    assert "unit" not in shown and "4" not in text.split()


def test_replace_rules_name_one_component_or_all() -> None:
    rules = [["state=^Borough of ", ""], ["Town of ", ""]]
    values = {"state": "Borough of X", "city": "Town of Y", "road": "Borough of Z"}
    got = apply_replace(values, rules)
    assert got == {"state": "X", "city": "Y", "road": "Borough of Z"}


def test_every_record_is_held_out_and_scorable() -> None:
    for cc in COUNTRIES:
        records = list(load(DATA / cc / "independent.jsonl"))
        assert len(records) == (900 if cc == "in" else 2000), cc
        assert len({r.id for r in records}) == len(records), cc
        evals = {r.id: r for r in load(DATA / cc / "eval.jsonl")}
        for r in records:
            assert bucket(r.id) == "eval", r.id
            assert r.id in evals and SOURCE_NOTE in r.source, r.id
            assert not check_render(r.input, r.components), r.id
            assert set(r.components) <= set(evals[r.id].components), r.id


def test_committed_sets_rebuild_exactly() -> None:
    for cc in COUNTRIES:
        records, _ = build(DATA / cc)
        lines = [r.to_json() for r in records]
        committed = (DATA / cc / "independent.jsonl").read_text(encoding="utf-8").splitlines()
        assert lines == committed, cc
