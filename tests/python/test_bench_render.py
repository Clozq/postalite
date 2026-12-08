"""Rendering components into input strings, and the render-back check used by T5."""

from __future__ import annotations

from bench.render import check_render, render, soften, unit_text


def test_soften() -> None:
    assert soften("PLEASANT GREEN Road") == "Pleasant Green Road"
    assert soften("1ST AVE NW") == "1st Ave NW"
    assert soften("Farm to Market 2280") == "Farm to Market 2280"


def test_us_render() -> None:
    parts = {
        "house_number": "1200",
        "road": "DEER MOSS LOOP",
        "unit": "APT 5106",
        "city": "NICEVILLE",
        "state": "fl",
        "postcode": "32578",
    }
    text, c = render("overture:x", "US", parts)
    assert text == "1200 Deer Moss Loop Apt 5106, Niceville, FL 32578"
    assert c["unit"] == "Apt 5106" and c["state"] == "FL"
    assert check_render(text, c) == []


def test_bare_unit_gets_a_designator() -> None:
    assert unit_text("a", "Apt 4", "US") == "Apt 4"
    assert unit_text("a", "#4", "US") == "#4"
    assert unit_text("id1", "4", "US") in {"Apt 4", "Unit 4", "#4"}
    assert unit_text("id1", "3", "GB") == "Flat 3"


def test_gb_render_without_unit() -> None:
    parts = {"house_number": "12", "road": "High Street", "city": "London", "postcode": "sw1a 1aa"}
    text, c = render("osm:node/1", "GB", parts)
    assert text == "12 High Street, London, SW1A 1AA"
    assert check_render(text, c) == []


def test_check_render_finds_problems() -> None:
    assert check_render("12 Main St, Austin", {"road": "Main St", "city": "Austin"}) == [
        "unlabelled tokens ['12']"
    ]
    assert "not found" in check_render("12 Main St", {"house_number": "12", "road": "Oak St"})[0]
    # The same token cannot serve two labels.
    assert check_render("12", {"house_number": "12", "unit": "12"}) != []


def test_messy_changes_keep_labels_true() -> None:
    import random

    from bench.build.messy import messy_record, state_name, street_type, typo, unit_format
    from bench.evalset import Record

    comps = {
        "house_number": "12",
        "road": "Main Street",
        "unit": "Apt 4",
        "city": "Austin",
        "state": "TX",
        "postcode": "78701",
    }
    rng = random.Random(1)
    c = dict(comps)
    assert street_type(c, rng) and c["road"] == "Main St"
    assert street_type(c, rng) and c["road"] == "Main Street"
    assert state_name(c, rng) and c["state"] == "Texas"
    assert unit_format(c, rng) and c["unit"] != "Apt 4" and c["unit"].endswith("4")
    t = {"road": "Maple Avenue"}
    assert (
        typo(t, rng) and t["road"] != "Maple Avenue" and sorted(t["road"]) == sorted("Maple Avenue")
    )

    record = Record("id18", "US", "12 Main Street Apt 4, Austin, TX 78701", comps, "s", "CC0-1.0")
    for seed in range(50):
        made = messy_record(record, random.Random(seed))
        if made is not None:
            assert check_render(made[0].input, made[0].components) == []
