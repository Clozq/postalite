"""F06: parse_address from Python (pypostal's shape) and the model file's metadata."""

from __future__ import annotations

import json
import struct

import postalite
import pytest

from training.train_parser import metadata, provenance, read_metadata


def test_shape_matches_pypostal() -> None:
    parts = postalite.parse_address("123 Main St, Springfield, IL 62704")
    assert parts == [
        ("123", "house_number"),
        ("main st", "road"),
        ("springfield", "city"),
        ("il", "state"),
        ("62704", "postcode"),
    ]
    assert postalite.parse_address("123 Main St", language="en", country="us")[0][1] == (
        "house_number"
    )


@pytest.mark.parametrize(
    ("text", "country", "want"),
    [
        ("Hauptstraße 5, 10115 Berlin", "de", [("hauptstraße", "road"), ("5", "house_number")]),
        (
            "12 Rue de Rivoli, 75001 Paris",
            "FR",
            [("12", "house_number"), ("rue de rivoli", "road")],
        ),
        ("Via Roma 10, 00184 Roma", "it", [("via roma", "road"), ("10", "house_number")]),
    ],
)
def test_launch_countries_parse_with_and_without_a_hint(
    text: str, country: str, want: list[tuple[str, str]]
) -> None:
    """F07: each launch country parses; a hint (any case) or none gives the street the same way."""
    for hint in (country, None, "JP"):
        assert postalite.parse_address(text, country=hint)[:2] == want, hint


@pytest.mark.parametrize(
    "text", ["", " ", ",,,", "\x00\x01", "🏠", "!!!", "1 Main St " * 1000, "‮12 Main St"]
)
def test_garbage_input_returns_a_list(text: str) -> None:
    parts = postalite.parse_address(text)
    assert isinstance(parts, list)
    assert all(isinstance(v, str) and v and isinstance(k, str) for v, k in parts)


def fake_model(meta: dict[str, object]) -> bytes:
    labels = [b"a", b"bc"]
    out = b"PLTP" + struct.pack("<II", 1, len(labels))
    for label in labels:
        out += bytes([len(label)]) + label
    bits = 8
    out += struct.pack("<If", bits, 0.5) + b"\0" * (4 * 3 * 2) + b"\0" * (2 * 256 * 2)
    raw = json.dumps(meta).encode()
    return out + struct.pack("<I", len(raw)) + raw


def test_model_metadata_round_trip() -> None:
    """T5: the model file carries its seed and data checksum where training wrote them."""
    assert read_metadata(fake_model({"seed": 7, "data_sha256": "ab"})) == {
        "seed": 7,
        "data_sha256": "ab",
    }
    with pytest.raises(ValueError, match="not a postalite"):
        read_metadata(b"nope")


def test_metadata_and_provenance_from_manifest() -> None:
    manifest = {
        "examples": {"sha256": "e1", "seed": 3, "rows": 10},
        "base_us": {"source": "Overture"},
        "base_gb": {"source": "OSM"},
    }
    meta = metadata(manifest)
    assert meta["data_sha256"] == "e1" and meta["sources"] == {"GB": "OSM", "US": "Overture"}
    full = {**meta, "seed": 1, "epochs": 6, "bits": 19, "train_examples": 9}
    text = provenance(full, 1234)
    assert "sha256 e1" in text and "- US: Overture" in text and "1,234 bytes" in text


def test_bundled_model_records_its_training() -> None:
    from pathlib import Path

    model = Path(__file__).resolve().parents[2] / "crates/postalite-core/data/model/parser.bin"
    meta = read_metadata(model.read_bytes())
    assert meta["seed"] == 20261208 and len(meta["data_sha256"]) == 64
    assert meta["epoch_reports"][-1]["dev_token_accuracy"] > 0.99


def test_notice_credits_the_model() -> None:
    from pathlib import Path

    notice = (Path(__file__).resolve().parents[2] / "NOTICE").read_text(encoding="utf-8")
    assert "Parser model" in notice and "2026-12-08" in notice
