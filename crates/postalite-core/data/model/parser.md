# parser.bin

The parser model bundled into postalite-core (format: crates/postalite-core/src/parser/model.rs).

- Licence: Apache-2.0, with the code (D-13). Training data credits: NOTICE and DATA_LICENSES.md.
- Trained by: `make train-parser` (training/train_parser.py, training/trainer), seed 20261208,
  6 epochs, 2^19 feature buckets, 1,089,081 training examples.
- Data: F05 examples, sha256 55e908dc2099f4b9bb01a295f4ae1bb17362680d8912d6c4820a6f21139d5cb0 (1,100,000 rows, data seed 20261208).
- Size: 10,487,086 bytes.

Sources of the training data:
- GB: OpenStreetMap, Geofabrik great-britain extract 2026-12-08
- US: Overture Maps addresses 2026-11-18.0
