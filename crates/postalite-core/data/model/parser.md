# parser.bin

The parser model bundled into postalite-core (format: crates/postalite-core/src/parser/model.rs).

- Licence: Apache-2.0, with the code (D-13). Training data credits: NOTICE and DATA_LICENSES.md.
- Trained by: `make train-parser` (training/train_parser.py, training/trainer), seed 20261208,
  6 epochs, 2^19 feature buckets, 2,210,081 training examples.
- Data: F05 examples, sha256 c78e556b72525f5069ddd84aa136e9c8655ee91b23fbf7b0500ba9b3c9ae4785 (2,232,188 rows, data seed 20261208).
- Size: 10,487,580 bytes.

Sources of the training data:
- AU: G-NAF November 2026, Geoscape Australia via data.gov.au
- BR: OpenStreetMap, Geofabrik brazil extract 2026-12-08
- CA: Overture Maps addresses 2026-11-18.0 (CC-BY-4.0)
- DE: Overture Maps addresses 2026-11-18.0 (DL-DE-BY-2.0, DL-DE-ZERO-2.0, CC-BY-4.0)
- ES: Overture Maps addresses 2026-11-18.0 (CC-BY-4.0)
- FR: Overture Maps addresses 2026-11-18.0 (etalab-2.0)
- GB: OpenStreetMap, Geofabrik great-britain extract 2026-12-08
- IN: OpenStreetMap, Geofabrik india extract 2026-12-08
- IT: Overture Maps addresses 2026-11-18.0 (CC-BY-4.0)
- US: Overture Maps addresses 2026-11-18.0
