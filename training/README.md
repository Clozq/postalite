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
   - The other eight launch countries (D-16) are written by the bench builders, which make each country's
     eval set and its training records from one read of the source (eval first, so the held-out check
     sees it):
     ```
     python -m bench.build.overture --country ca|de|es|fr|it --train-cache $CACHE --train-count 150000
     python -m bench.build.au_gnaf --psv <G-NAF PSV folder> --release "G-NAF November 2026" --train-cache $CACHE
     python -m bench.build.osm --country in|br --pbf <Geofabrik extract> --train-cache $CACHE
     ```
     `make_data` stops before building when any of these base files is missing.
   - All keep only train-bucket ids, and only addresses not held out in any `bench/data` eval set under
     another id (`bench.split.usable_for_training`).
2. **Build** (cache only, no network): each record is rendered as a typed address, then gets 0 to 3
   changes drawn from a generator seeded with the build seed and the record id: street type or directional
   abbreviated or spelled out (F03's dictionaries), casing, a part dropped, a typo, unit format, state
   spelled out, no commas, a different clause layout, a country name, a PO box.
3. **Check**: a label coverage report and a 200-example spot-check, written to `report.json`.

The cache folder (`POSTALITE_TRAIN_CACHE`, default `~/.cache/postalite-training`) holds:

| File | What |
|---|---|
| `base/<cc>.jsonl.gz` | base records per launch country: id, country, raw parts, source, licence |
| `examples.jsonl.gz` | `{"id","country","source","licence","input","tokens":[[start,end,label]],"noise"}` |
| `manifest.json` | sources, dates, row counts, sha256 of each file's uncompressed contents, seed |
| `report.json` | label coverage per country, noise counts, spot-check result |

Tokens are the whitespace-separated pieces of each component with any commas at their edges left out;
every character of the input that is not a space or a comma sits in exactly one token.

Licences: Overture rows (US, CA, DE, ES, FR, IT) carry their recorded licence (public domain, CC0, PDDL,
CC BY 4.0, Etalab 2.0, DL-DE BY/Zero 2.0); GB, IN and BR rows are a Derivative Database of OpenStreetMap
under the ODbL; AU rows come from G-NAF under the Open G-NAF EULA. See `DATA_LICENSES.md` and `NOTICE`.
