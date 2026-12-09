# postalite

A small, modern address parser, normalizer and matcher that speaks libpostal's API and runs in
Python, Node and the browser.

> Status: early development. Nothing is published yet.

## Install

```sh
pip install postalite
```

Prebuilt wheels for Linux (x64 and arm64, glibc and musl), macOS (Intel and Apple) and Windows
x64, for every Python from 3.9 up: no compiler, no data download, the model is inside. Other
platforms build from the source package with a Rust toolchain.

## Use (Python)

```python
import postalite

postalite.parse_address("Flat 3, 12 High Street, Cambridge, CB2 1TN")
# [('flat 3', 'unit'), ('12', 'house_number'), ('high street', 'road'),
#  ('cambridge', 'city'), ('cb2 1tn', 'postcode')]

postalite.parse_address("Hauptstraße 5, 10115 Berlin", country="de")
# [('hauptstraße', 'road'), ('5', 'house_number'), ('10115', 'postcode'), ('berlin', 'city')]

postalite.expand_address("123 Main St")
# ['123 main street', '123 main saint']

r = postalite.match(
    "500 N Michigan Ave Apt 4B, Chicago, IL 60611",
    "500 North Michigan Avenue #4b, Chicago IL 60611",
)
r.verdict, round(r.score, 2)  # ('same', 1.0); r.reasons lists each component compared

postalite.dedupe(
    [
        "10 Downing Street, London, SW1A 2AA",
        "12 High St, Cambridge CB2 1TN",
        "10 downing st london sw1a2aa",
    ]
)
# [[0, 2], [1]]
```

Both mirror libpostal's (pypostal's) functions and return shapes. Parsing covers ten countries: the
US, GB, Canada, Australia, India, Germany, France, Spain, Italy and Brazil, each in its local format.
`country=` (an ISO code, any case) is an optional hint; without it the format is detected, and an
address from elsewhere still gets a best-effort parse. Accuracy per country, against libpostal and
others: `bench/results/`.

`match` (libpostal has no equivalent) says `same`, `different` or `unsure`, with a score and the
reasons. A different or missing house number, unit or PO box, a different street (including "N"
for "S"), house name or place is never `same`; a street or town name that only nearly agrees
("Hill St" and "Mill St") is at most `unsure`, though two swapped letters are taken as a typo.
`dedupe` groups a list into clusters of the same place, comparing only addresses that share a
postcode, city or street word with the house number, so 100,000 addresses take seconds.

## Coming from libpostal (pypostal)

Change the import; the calls stay the same:

```python
# from postal.parser import parse_address
# from postal.expand import expand_address
from postalite.compat.expand import expand_address
from postalite.compat.parser import parse_address

parse_address("The Book Club 100-106 Leonard St Shoreditch London EC2A 4RH, United Kingdom")
expand_address("Quatre vingt douze Ave des Champs-Élysées")
```

`parse_address(address, language=None, country=None)` and `expand_address(address,
languages=None, ...)` take pypostal's arguments, and `postalite.compat.expand` has libpostal's
`ADDRESS_*` flags. Differences:

- `expand_address`'s text options (`latin_ascii`, `lowercase`, `expand_numex`, `roman_numerals`
  and the rest, listed in `postalite.compat.expand.IGNORED_OPTIONS`) are accepted and ignored:
  text is always cleaned one way (Unicode form, lower case, accents stripped).
- Abbreviations expand from the English dictionary only ("St", "Ave", "Apt"...). Without
  `languages`, an address with a French, Spanish, Italian, German or Portuguese street word
  ("rue", "calle", "via", "-straße", "rua"...) keeps its words as written. Number words are not
  turned into digits, so "Quatre vingt douze" stays words where libpostal gives "92".
- Parsing covers the ten launch countries; elsewhere it is a best effort. In pypostal's example
  above, "Shoreditch" (no comma before it) is read as part of the road, not a suburb.
- `postal.near_dupe`, `postal.dedupe` and `postal.normalize` have no counterpart; use
  `postalite.match` and `postalite.dedupe`.

## Command line

```sh
postalite parse "10 Downing Street, London SW1A 2AA"
postalite parse --csv customers.csv --column address --out parsed.csv
postalite expand --csv - < addresses.csv
postalite match --csv orders.csv --columns billing shipping --country us
```

The output is CSV: every input column, then one column per label (`parse`), `expansions` joined
with `|` (`expand`), or `verdict` and `score` (`match`). Without addresses or `--csv` it reads a
CSV from stdin; a file with one column (two for `match`) needs no `--column`.

## Develop

Requirements: Rust (stable), [uv](https://docs.astral.sh/uv/), GNU make.

```sh
make check   # format, lint, types and tests for every layer
make wheels  # every release wheel, cross-built (rustup targets, ziglang, cargo-xwin)
```

CI (`.github/workflows/release.yml`) builds the same wheels natively and installs each into a
clean environment on its own OS.

## License

Apache-2.0. See `LICENSE` and `NOTICE` (which lists every bundled data source).
