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


def test_launch_country_templates() -> None:
    """F07: each new country renders in its own order and renders back cleanly."""
    cases = {
        "CA": (
            {
                "house_number": "24",
                "road": "Sussex Drive",
                "city": "Ottawa",
                "state": "on",
                "postcode": "k1m 1m4",
            },
            "24 Sussex Drive, Ottawa, ON K1M 1M4",
        ),
        "AU": (
            {
                "unit": "Unit 5",
                "house_number": "15",
                "road": "Hargrave Street",
                "city": "Scullin",
                "state": "ACT",
                "postcode": "2614",
            },
            "Unit 5, 15 Hargrave Street, Scullin ACT 2614",
        ),
        "DE": (
            {"road": "Hauptstraße", "house_number": "5a", "postcode": "10115", "city": "Berlin"},
            "Hauptstraße 5a, 10115 Berlin",
        ),
        "FR": (
            {"house_number": "12", "road": "Rue de Rivoli", "postcode": "75001", "city": "Paris"},
            "12 Rue de Rivoli, 75001 Paris",
        ),
        "ES": (
            {"road": "Calle Mayor", "house_number": "3", "postcode": "28013", "city": "Madrid"},
            "Calle Mayor 3, 28013 Madrid",
        ),
        "IT": ({"road": "Via Roma", "house_number": "10", "city": "Roma"}, "Via Roma 10, Roma"),
        "BR": (
            {
                "road": "Avenida Paulista",
                "house_number": "1578",
                "suburb": "Bela Vista",
                "city": "São Paulo",
                "state": "SP",
                "postcode": "01310-200",
            },
            "Avenida Paulista, 1578, Bela Vista, São Paulo SP, 01310-200",
        ),
        "IN": (
            {
                "house_number": "42",
                "road": "MG Road",
                "suburb": "Shivajinagar",
                "city": "Bengaluru",
                "state": "Karnataka",
                "postcode": "560001",
            },
            "42, MG Road, Shivajinagar, Bengaluru, Karnataka 560001",
        ),
    }
    for country, (parts, want) in cases.items():
        text, c = render("id:1", country, parts)
        assert text == want, country
        assert check_render(text, c) == [], country


def test_osm_tag_rules() -> None:
    from bench.build.osm import parts_from_tags

    br = {"addr:street": "Rua A", "addr:housenumber": "10", "addr:city": "Recife"}
    assert parts_from_tags("BR", {**br, "addr:postcode": "50000000"}) == {
        "house_number": "10",
        "road": "Rua A",
        "city": "Recife",
        "postcode": "50000-000",
    }
    assert parts_from_tags("BR", br) is None  # Brazil needs its CEP
    india = {"addr:street": "MG Road", "addr:city": "Bengaluru"}
    assert parts_from_tags("IN", {**india, "addr:postcode": "560 001"}) == {
        "road": "MG Road",
        "city": "Bengaluru",
        "postcode": "560001",
    }
    assert parts_from_tags("IN", {**india, "addr:postcode": "5600"}) == india_parts()
    assert parts_from_tags("IN", {"addr:street": "MG Road"}) is None
    assert parts_from_tags("IN", {**india, "addr:housenumber": "ram book depot"}) is None
    assert parts_from_tags("IN", {**india, "addr:street": "MG Road, Shivajinagar"}) is None


def india_parts() -> dict[str, str]:
    return {"road": "MG Road", "city": "Bengaluru"}


def test_osm_eval_spread_caps_each_city() -> None:
    from bench.build.osm import spread
    from bench.evalset import Record

    def rec(i: int, city: str) -> Record:
        return Record(f"osm:node/{i}", "BR", "x", {"city": city}, "s", "ODbL-1.0")

    records = [rec(i, "Fortaleza") for i in range(500)] + [
        rec(1000 + i, f"C{i}") for i in range(90)
    ]
    out = spread(records, 100)
    assert len(out) == 100
    assert sum(r.components["city"] == "Fortaleza" for r in out) == 10
