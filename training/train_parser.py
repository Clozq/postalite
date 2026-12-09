"""Train the parser model from F05's examples and bundle it into the core.

    python -m training.train_parser --cache ~/postalite-work/cache/training

Runs the Rust trainer (training/trainer) on ``examples.jsonl.gz``, writes the model to
``crates/postalite-core/data/model/parser.bin`` and its provenance to ``parser.md`` next to it. The
model metadata records the seed, epochs, feature-table size, data checksum and the sources, so the
same cache and seed rebuild the same bytes. Run on the heavy-work machine.
"""

from __future__ import annotations

import argparse
import json
import struct
import subprocess
from pathlib import Path
from typing import Any

from training.build import examples_path
from training.cache import default_cache, read_manifest

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "crates" / "postalite-core" / "data" / "model"
SEED = 20261208
BITS = 19
EPOCHS = 6


def read_metadata(model: bytes) -> dict[str, Any]:
    """The JSON metadata at the end of a model file (format in parser/model.rs)."""
    if model[:4] != b"PLTP":
        raise ValueError("not a postalite parser model")
    at = 8
    (n,) = struct.unpack_from("<I", model, at)
    at += 4
    for _ in range(n):
        at += 1 + model[at]
    (bits,) = struct.unpack_from("<I", model, at)
    at += 4 + 4 + 4 * (n + 1) * n + 2 * (1 << bits) * n
    (length,) = struct.unpack_from("<I", model, at)
    meta: dict[str, Any] = json.loads(model[at + 4 : at + 4 + length].decode("utf-8"))
    return meta


def metadata(manifest: dict[str, Any]) -> dict[str, Any]:
    """What the model records about its data: checksum, row counts and sources."""
    examples = manifest["examples"]
    return {
        "data_sha256": examples["sha256"],
        "data_seed": examples["seed"],
        "data_rows": examples["rows"],
        "sources": {
            key.removeprefix("base_").upper(): manifest[key]["source"]
            for key in sorted(manifest)
            if key.startswith("base_")
        },
        "licence": "Apache-2.0 (model); data credits in NOTICE and DATA_LICENSES.md",
    }


def provenance(meta: dict[str, Any], size: int) -> str:
    seed, epochs, bits = meta["seed"], meta["epochs"], meta["bits"]
    trained, rows, data_seed = meta["train_examples"], meta["data_rows"], meta["data_seed"]
    sources = "\n".join(f"- {country}: {source}" for country, source in meta["sources"].items())
    return f"""# parser.bin

The parser model bundled into postalite-core (format: crates/postalite-core/src/parser/model.rs).

- Licence: Apache-2.0, with the code (D-13). Training data credits: NOTICE and DATA_LICENSES.md.
- Trained by: `make train-parser` (training/train_parser.py, training/trainer), seed {seed},
  {epochs} epochs, 2^{bits} feature buckets, {trained:,} training examples.
- Data: F05 examples, sha256 {meta["data_sha256"]} ({rows:,} rows, data seed {data_seed}).
- Size: {size:,} bytes.

Sources of the training data:
{sources}
"""


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--cache", type=Path, default=default_cache())
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--bits", type=int, default=BITS)
    ap.add_argument("--epochs", type=int, default=EPOCHS)
    ap.add_argument("--out", type=Path, default=MODEL_DIR / "parser.bin")
    args = ap.parse_args(argv)

    meta = metadata(read_manifest(args.cache))
    cmd = ["cargo", "run", "--release", "--quiet", "-p", "postalite-train", "--"]
    cmd += ["--examples", str(examples_path(args.cache)), "--out", str(args.out)]
    cmd += ["--seed", str(args.seed), "--bits", str(args.bits), "--epochs", str(args.epochs)]
    cmd += ["--meta", json.dumps(meta, sort_keys=True)]
    subprocess.run(cmd, cwd=ROOT, check=True)  # noqa: S603

    full = read_metadata(args.out.read_bytes())
    args.out.with_suffix(".md").write_text(
        provenance(full, args.out.stat().st_size), encoding="utf-8"
    )
    print(json.dumps(full["epoch_reports"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
