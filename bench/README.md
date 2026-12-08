# Benchmark

Scores address parsers on held-out US and GB addresses, using libpostal's labels.

```
make bench                      # every parser installed here; results in bench/results/
make bench BENCH_ARGS="--tools usaddress --limit 500"
```

Heavy parsers (libpostal with its 1.8 GB model, deepparse with PyTorch) run in their own folder on a
separate machine: `bench/setup_remote.sh` builds libpostal and a venv from `bench/requirements.txt`
there, then prints the `make bench` line to run. None of these tools is a postalite dependency.
Install sizes need the model folders named in `BENCH_LIBPOSTAL_PREFIX`, `BENCH_LIBPOSTAL_DATA` and
`BENCH_DEEPPARSE_CACHE`; without them the size is reported as n/a rather than a partial number.

## Eval sets (`bench/data/`)

| File | Records | Source |
|---|---|---|
| `us/eval.jsonl` | 10,000 | National Address Database and non-share-alike OpenAddresses rows, read through Overture Maps (release 2026-11-18.0) |
| `gb/eval.jsonl` | 5,000 | OpenStreetMap addresses in Great Britain (ODbL) |
| `us/messy.jsonl`, `gb/messy.jsonl` | 200 each | typed variants of eval records: lower case, no commas, street type shortened or spelled out, a typo, a missing city or postcode, another unit format, a state spelled out |

One record per line: `{"id", "country", "input", "components": {label: value}, "source", "licence"}`.
Labels are `house_number`, `road`, `unit`, `city`, `state`, `postcode`. The input is written from the
components (`bench/render.py`), so every label can be found in it; capitals from government files are
softened to title case.

A record is in an eval set only if its source id falls in the eval bucket: the md5 of the id, first 8
hex digits, mod 100 equals 0 (`bench/split.py`). Training also drops any record whose address
(house number, canonical street, unit, postcode) matches an eval record, because one address can
sit under several ids (an OSM building and the node inside it; NAD and OpenAddresses):
`usable_for_training(id, components, held_out_keys(eval files))`. `tests/python/test_bench_split.py`
fails if any committed record breaks the bucket rule.

## Scoring (`bench/metrics.py`)

Each label is compared after light normalization: Unicode NFKC, case folded, every character that is
not a letter or digit becomes a space, spaces collapsed. A right value is a true positive; a wrong
value is one false positive and one false negative; a missing value is a false negative; a value for
a label the record does not have is a false positive. Labels outside the six above are not scored.
Exact match means every label of the address is right. Latency is one address at a time on one
thread after a warm-up; peak memory is the parser's own process; install size counts the package, its
Python dependencies and any model data it loads.

## Label maps (`bench/runners/`)

libpostal already uses these labels. The other tools map as follows; tags not listed are dropped,
and neighbouring tokens with the same label are joined.

| usaddress tag | label |
|---|---|
| AddressNumberPrefix, AddressNumber, AddressNumberSuffix | house_number |
| StreetNamePreModifier, StreetNamePreDirectional, StreetNamePreType, StreetName, StreetNamePostType, StreetNamePostDirectional, StreetNamePostModifier | road |
| OccupancyType, OccupancyIdentifier, SubaddressType, SubaddressIdentifier | unit |
| BuildingName, LandmarkName, Recipient | house (not scored) |
| PlaceName | city |
| StateName | state |
| ZipCode, ZipPlus4 | postcode |
| CountryName | country (not scored) |
| USPSBoxType, USPSBoxID, USPSBoxGroupType, USPSBoxGroupID | po_box (not scored) |

| deepparse tag | label |
|---|---|
| StreetNumber | house_number |
| StreetName, Orientation | road |
| Unit | unit |
| Municipality | city |
| Province | state |
| PostalCode | postcode |
| GeneralDelivery | po_box (not scored) |

usaddress runs on US sets only. postalite's runner switches on when its parser lands (F06).

## Licences

`us/` records each name their source and licence. `gb/` is a Derivative Database of OpenStreetMap
under the ODbL 1.0; see `gb/LICENSE.md`. See also `DATA_LICENSES.md` and `NOTICE` at the repo root.
