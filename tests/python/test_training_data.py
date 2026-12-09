"""F05: training data built from a small fixture cache (no network, no real downloads)."""

from __future__ import annotations

import random
import socket
from pathlib import Path

import pytest

from bench.render import render
from bench.split import address_key, bucket
from training import make_data
from training.build import build, examples_path, make_example
from training.cache import (
    Base,
    base_path,
    read_jsonl_gz,
    read_manifest,
    write_base,
    write_jsonl_gz,
)
from training.fetch_gb import parts_from_tags
from training.fetch_us import query
from training.layout import TRAIN_LABELS, Address, components, realize, span_problems
from training.noise import CHANGES, apply_noise, street_forms
from training.report import coverage, missing_labels, spot_check

ROADS = ("Main Street", "N Oak Ave", "Elm Road", "West Lake Drive", "Mill Lane", "High St")
CITIES = ("Springfield", "Riverton", "Lakewood", "Fairview")


def train_ids(prefix: str, n: int) -> list[str]:
    ids: list[str] = []
    i = 0
    while len(ids) < n:
        rid = f"{prefix}{i}"
        if bucket(rid) == "train":
            ids.append(rid)
        i += 1
    return ids


def eval_id(prefix: str) -> str:
    i = 0
    while bucket(f"{prefix}{i}") != "eval":
        i += 1
    return f"{prefix}{i}"


def us_base(rid: str, i: int) -> Base:
    parts = {
        "house_number": str(100 + i),
        "road": ROADS[i % len(ROADS)].upper(),
        "city": CITIES[i % len(CITIES)].upper(),
        "state": ("TX", "CA", "NY", "FL")[i % 4],
        "postcode": f"{70000 + i:05d}",
    }
    if i % 3 == 0:
        parts["unit"] = str(i % 40 + 1)
    return Base(rid, "US", parts, "fixture", "LicenseRef-Public-Domain-US")


def gb_base(rid: str, i: int) -> Base:
    parts = {"road": ROADS[i % len(ROADS)], "city": CITIES[i % 4], "postcode": f"AB{i % 9} 1CD"}
    if i % 4:
        parts["house_number"] = str(i + 1)
    if i % 4 != 1:
        parts["house"] = "Rose Cottage"
    if i % 5 == 0:
        parts["suburb"] = "Northside"
    if i % 6 == 0:
        parts["unit"] = str(i % 7 + 1)
    return Base(rid, "GB", parts, "fixture OSM", "ODbL-1.0")


OTHER = {  # the launch countries whose base files come from the bench builders, with a state value
    "CA": "ON",
    "AU": "NSW",
    "IN": "Karnataka",
    "DE": "",
    "FR": "",
    "ES": "",
    "IT": "",
    "BR": "SP",
}
POSTCODES = {"CA": "K1A 0B1", "IN": "560001", "BR": "01310-100", "AU": "2000"}


def other_base(country: str, rid: str, i: int) -> Base:
    parts = {
        "house_number": str(i + 1),
        "road": ("Rue de la Paix", "Via Roma", "Calle Mayor", "N King Street")[i % 4],
        "city": CITIES[i % 4],
        "postcode": POSTCODES.get(country, f"{10000 + i:05d}"),
    }
    if OTHER[country]:
        parts["state"] = OTHER[country]
    if country in ("CA", "AU", "IN", "BR") and i % 2 == 0:
        parts["unit"] = str(i % 9 + 1)
    return Base(rid, country, parts, "fixture", "CC-BY-4.0")


@pytest.fixture
def cache(tmp_path: Path) -> Path:
    write_base(
        tmp_path, "US", [us_base(r, i) for i, r in enumerate(train_ids("overture:fx", 180))], {}
    )
    write_base(
        tmp_path, "GB", [gb_base(r, i) for i, r in enumerate(train_ids("osm:node/", 120))], {}
    )
    for cc in OTHER:
        ids = train_ids(f"fx:{cc}:", 40)
        write_base(tmp_path, cc, [other_base(cc, r, i) for i, r in enumerate(ids)], {})
    return tmp_path


ROWS = 300 + 40 * len(OTHER)
PER_COUNTRY = {"GB": 120, "US": 180, **{cc: 40 for cc in OTHER}}


def test_build_writes_one_example_per_usable_record(cache: Path) -> None:
    """T1: the fixture builds the expected number of examples, recorded in the manifest."""
    entry = build(cache, 7, frozenset())
    assert entry["rows"] == ROWS
    assert entry["per_country"] == dict(sorted(PER_COUNTRY.items()))
    assert read_manifest(cache)["examples"]["rows"] == ROWS
    assert sum(1 for _ in read_jsonl_gz(examples_path(cache))) == ROWS


def test_same_seed_same_bytes_other_seed_differs(cache: Path) -> None:
    """T2: determinism, and the seed matters."""
    first = build(cache, 7, frozenset())
    bytes_a = examples_path(cache).read_bytes()
    second = build(cache, 7, frozenset())
    assert examples_path(cache).read_bytes() == bytes_a
    assert first["sha256"] == second["sha256"]
    assert build(cache, 8, frozenset())["sha256"] != first["sha256"]


def test_example_does_not_depend_on_other_records(cache: Path) -> None:
    """T2: an example depends only on its record and the seed, not on build order."""
    base = us_base(train_ids("overture:fx", 1)[0], 0)
    assert make_example(base, 7) == make_example(base, 7)


def test_coverage_lists_every_label_per_country(cache: Path) -> None:
    """T3: the report has a count for every training label in each country."""
    build(cache, 7, frozenset())
    report = coverage(examples_path(cache))
    assert report["rows"] == PER_COUNTRY
    for country in PER_COUNTRY:
        assert set(report["labels"][country]) == set(TRAIN_LABELS)
    assert report["labels"]["GB"]["house"] > 0 and report["labels"]["GB"]["suburb"] > 0
    assert report["labels"]["US"]["state"] > 0 and report["labels"]["US"]["unit"] > 0
    assert missing_labels(report) == []
    assert report["noise"]


def test_spot_check_passes_and_catches_a_bad_example(cache: Path, tmp_path: Path) -> None:
    """T4: real examples label their input exactly; a broken one is reported."""
    build(cache, 7, frozenset())
    result = spot_check(examples_path(cache), 200, 1)
    assert result["checked"] == 200 and result["problems"] == {}
    bad = tmp_path / "bad.jsonl.gz"
    write_jsonl_gz(bad, [{"id": "x", "input": "12 Main St", "tokens": [[0, 2, "house_number"]]}])
    assert spot_check(bad, 200, 1)["problems"] == {"x": ["unlabelled characters 'MainSt'"]}


def test_eval_and_held_out_records_never_become_examples(tmp_path: Path) -> None:
    """T5: an eval-bucket id and an address held out under another id are both dropped."""
    ids = train_ids("overture:lk", 3)
    held = us_base(ids[0], 1)
    records = [held, us_base(ids[1], 2), us_base(ids[2], 3), us_base(eval_id("overture:lk"), 4)]
    write_base(tmp_path, "US", records, {})
    write_base(tmp_path, "GB", [], {})
    _, comps = render(held.id, "US", held.parts)
    entry = build(tmp_path, 7, frozenset({address_key(comps)}))
    assert entry["rows"] == 2 and entry["dropped"] == {"held_out": 2}
    kept = {ex["id"] for ex in read_jsonl_gz(examples_path(tmp_path))}
    assert kept == {ids[1], ids[2]}


@pytest.mark.parametrize("country", ["US", "GB", *OTHER])
def test_every_change_keeps_labels_exact(country: str) -> None:
    """T6: each noise change, alone, leaves tokens that label the text exactly."""
    applied = set()
    for i in range(60):
        if country == "US":
            base = us_base(f"overture:n{i}", i)
        elif country == "GB":
            base = gb_base(f"osm:node/{i}", i)
        else:
            base = other_base(country, f"fx:{i}", i)
        _, comps = render(base.id, country, base.parts)
        for name, change in CHANGES[country].items():
            addr = Address(country, dict(comps))
            before = realize(addr)
            if change(addr, random.Random(i)):
                applied.add(name)
                text, tokens = realize(addr)
                assert span_problems(text, tokens) == [], (name, text, tokens)
                assert (text, tokens) != before or name == "layout", name
    assert applied == set(CHANGES[country])


def test_noise_draw_is_mostly_light() -> None:
    """A third or so of examples stay clean; none get more than three changes."""
    base = us_base("overture:x", 0)
    _, comps = render(base.id, "US", base.parts)
    sizes = []
    for i in range(400):
        addr = Address("US", dict(comps))
        apply_noise(addr, random.Random(i))
        sizes.append(len([n for n in addr.noise if n not in ("street_only", "locality_only")]))
    assert max(sizes) <= 3
    assert 0.25 < sizes.count(0) / len(sizes) < 0.55


def test_realize_spans_and_components() -> None:
    addr = Address(
        "US",
        {"house_number": "12", "road": "Main St,", "unit": "Apt 4", "city": "Austin",
         "state": "TX", "postcode": "78701"},
    )  # fmt: skip
    text, tokens = realize(addr)
    assert text == "12 Main St Apt 4, Austin, TX 78701"
    assert components(text, tokens)["road"] == "Main St"
    addr.commas = False
    addr.layout = "unit_first"
    assert realize(addr)[0] == "Apt 4 12 Main St Austin TX 78701"
    with pytest.raises(ValueError, match="unknown labels"):
        realize(Address("US", {"street": "x"}))


def test_street_forms_come_from_the_dictionary() -> None:
    forms = street_forms()
    assert forms["street"][0] == "street" and "st" in forms["street"]
    assert "ave" in forms["avenue"] and forms["ave"] == forms["avenue"]
    assert all(len(f) >= 2 and f.isalpha() for group in forms.values() for f in group)


def test_build_needs_no_network(cache: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """T7: building from the cache opens no connection."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("network used")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    assert build(cache, 7, frozenset())["rows"] == ROWS


def test_make_data_end_to_end_on_fixture(cache: Path) -> None:
    """T1/T3/T4: the command builds, reports and checks; the minimum is enforced."""
    args = ["--cache", str(cache), "--min-examples", str(ROWS)]
    assert make_data.main(args) == 0
    assert (cache / "report.json").exists()
    assert make_data.main(["--cache", str(cache), "--min-examples", str(ROWS + 1)]) == 1


def test_make_data_stops_when_a_country_base_is_missing(cache: Path) -> None:
    """A launch country without its base file stops the run before anything is built."""
    base_path(cache, "BR").unlink()
    assert make_data.main(["--cache", str(cache), "--min-examples", "1"]) == 1
    assert not examples_path(cache).exists()


def test_gb_tags_need_a_complete_address() -> None:
    tags = {"addr:housenumber": "3", "addr:street": "High St", "addr:town": "Ely",
            "addr:postcode": "CB7 4AA", "addr:housename": "The Lodge",
            "addr:unit": "2"}  # fmt: skip
    assert parts_from_tags(tags) == {
        "house_number": "3", "house": "The Lodge", "road": "High St", "city": "Ely",
        "postcode": "CB7 4AA", "unit": "2",
    }  # fmt: skip
    assert parts_from_tags({**tags, "addr:housenumber": ""})["house"] == "The Lodge"  # type: ignore[index]
    assert parts_from_tags({**tags, "addr:postcode": ""}) is None
    assert parts_from_tags({**tags, "addr:housenumber": "3;5"}) is None


def test_us_query_takes_only_train_rows() -> None:
    sql = query(["a.parquet"], 10)
    assert "not ((('0x' || substr(md5('overture:' || id)" in sql
    assert "<= 10" in sql


def test_missing_labels_are_per_country() -> None:
    """A country losing a label it should have is reported even if another country has it."""
    full = {label: 1 for label in TRAIN_LABELS}
    report = {"labels": {"US": full, "GB": {**full, "unit": 0}}}
    assert missing_labels(report) == ["GB:unit"]


def test_unit_rewrite_keeps_multiword_units() -> None:
    from training.noise import unit_format

    addr = Address("US", {"unit": "Ste 100 Rear"})
    assert not unit_format(addr, random.Random(0))
    addr = Address("US", {"unit": "Apt"})
    assert not unit_format(addr, random.Random(0))
    addr = Address("US", {"unit": "#12"})
    assert unit_format(addr, random.Random(0)) and addr.comps["unit"].endswith("12")


def test_partial_addresses() -> None:
    from training.noise import PARTIAL

    base = us_base("overture:p", 0)
    _, comps = render(base.id, "US", base.parts)
    street = Address("US", dict(comps))
    assert PARTIAL["street_only"][0](street, random.Random(0))
    assert set(street.comps) == {"house_number", "road", "unit"}
    town = Address("US", dict(comps))
    assert PARTIAL["locality_only"][0](town, random.Random(0))
    assert set(town.comps) == {"city", "state", "postcode"}
    for addr in (street, town):
        assert span_problems(*realize(addr)) == []
    shares = [0, 0]
    for i in range(2000):
        addr = Address("US", dict(comps))
        apply_noise(addr, random.Random(i))
        shares[0] += "street_only" in addr.noise
        shares[1] += "locality_only" in addr.noise
    assert 60 < shares[0] < 140 and 30 < shares[1] < 95
