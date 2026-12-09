# training/

Scripts that build postalite's training data (F05) and train its models (F06 onward). Nothing here ships
in a package.

## Training data

```
make train-data PYTHON=~/postalite-work/venv/bin/python \
  TRAIN_ARGS="--cache ~/postalite-work/cache/training --pbf great-britain-261208.osm.pbf"
```

1. **Fetch** (only when the cache has no base records for a country):
   - US: approved rows of Overture Maps' addresses theme (NAD minus USDOT-flagged states, OpenAddresses
     non-share-alike), read from Overture's public bucket with DuckDB (D-15).
   - GB: OpenStreetMap through Geofabrik's Great Britain extract, md5-checked, then deleted.
   - Both keep only train-bucket ids, and only addresses not held out in any `bench/data` eval set under
     another id (`bench.split.usable_for_training`).
2. **Build** (cache only, no network): each record is rendered as a typed address, then gets 0 to 3
   changes drawn from a generator seeded with the build seed and the record id: street type or directional
   abbreviated or spelled out (F03's dictionaries), casing, a part dropped, a typo, unit format, state
   spelled out, no commas, a different clause layout, a country name, a PO box.
3. **Check**: a label coverage report and a 200-example spot-check, written to `report.json`.

The cache folder (`POSTALITE_TRAIN_CACHE`, default `~/.cache/postalite-training`) holds:

| File | What |
|---|---|
| `base/us.jsonl.gz`, `base/gb.jsonl.gz` | fetched records: id, country, raw parts, source, licence |
| `examples.jsonl.gz` | `{"id","country","source","licence","input","tokens":[[start,end,label]],"noise"}` |
| `manifest.json` | sources, dates, row counts, sha256 of each file's uncompressed contents, seed |
| `report.json` | label coverage per country, noise counts, spot-check result |

Tokens are the whitespace-separated pieces of each component with any commas at their edges left out;
every character of the input that is not a space or a comma sits in exactly one token.

Licences: US rows carry their recorded licence (public domain, CC0, PDDL or CC BY 4.0); GB rows are a
Derivative Database of OpenStreetMap under the ODbL. See `DATA_LICENSES.md` and `NOTICE`.
