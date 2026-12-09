# Adding a country

postalite parses the ten launch countries well and everything else on a best-effort basis. A new
country needs open address data, an eval set, training data and a retrained model, all reviewed
for licensing first. Open an issue before starting, so the data source can be agreed.

## 1. Choose the data, and check its licence

- Use a source that publishes structured addresses (house number, street, unit, city, region,
  postcode) under a licence that allows a redistributed model. Examples: a national address file
  under an open government licence, a source read through Overture Maps' addresses theme with an
  open licence, or OpenStreetMap (ODbL).
- Add a row to `DATA_LICENSES.md`: the source, its licence, whether attribution or share-alike
  applies, and what it obliges. Add the credit to `NOTICE`.
- Never use rows marked proprietary, and never use data you cannot name and link.

## 2. Build the eval set first

The eval set is held out by a stable hash of each source id (`bench/split.py`). Training then
drops any address that matches an eval record under another id.

1. Write a builder under `bench/build/` or extend one: `overture.py` (Overture rows),
   `osm.py` (Geofabrik extracts) and `au_gnaf.py` (one national file) are the patterns. It writes
   `bench/data/<cc>/eval.jsonl` (2,000 records where the data allows) and the country's training
   records in one read of the source.
2. Add the country to `TEMPLATES` in `bench/render.py`: the order a person writes the parts in.
3. Generate `messy.jsonl` (`bench/build/messy.py`) and `opencage.jsonl`
   (`python -m bench.opencage_sets`; OpenCage's templates already cover almost every country).
4. Add `bench/data/<cc>/LICENSE.md` with the source and its credit, and a row to the table in
   `bench/README.md`.

`tests/python/test_bench_split.py` fails if any eval record breaks the bucket rule, and
`test_bench_opencage_sets.py` fails if the OpenCage-layout set doesn't rebuild exactly.

## 3. Train

1. Add the country to `COUNTRIES` in `training/build.py` and its layouts to
   `training/layout.py`: the clause orders people use, with their separators.
2. Add it to `LAUNCH_COUNTRIES` in `crates/postalite-core/src/parser/mod.rs`, so `country=` takes
   it as a hint.
3. Run `make train-data` and `make train-parser` on a machine with room for the data
   (training/README.md). The model is written into the core and must stay small: the whole
   package has a 50 MB budget.

## 4. Golden cases and the benchmark

- Add hand-checked cases to `tests/golden/parse_address.jsonl` (inputs and the exact parts
  expected). Every binding runs these, and they must pass byte for byte.
- Add the country to `COUNTRIES` in `bench/pairs.py` and `bench/report.py`, and its display name to
  `NAMES` in `bench/report.py`.
- Run `make bench` with libpostal installed (`bench/setup_remote.sh`), then `python -m
  bench.match_report` and `python -m bench.report`. Commit the result files and the regenerated
  `BENCHMARK.md`.
- postalite's F1 should be at least libpostal's on the country's clean, messy and OpenCage-layout sets.
  If it is not, say so in the pull request.

## 5. Check and open the pull request

`make check` and `make check-js` must pass. In the pull request, link the data source and its
licence, give the eval set's size and limits, and include the benchmark rows for the country.
