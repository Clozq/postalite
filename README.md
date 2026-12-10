# postalite

A small, modern address parser, normalizer and matcher that speaks libpostal's API and runs in
Python, Node and the browser.

> Status: 0.1.0, the first release. The API may still change before 1.0.

<!-- benchmark:start -->
| | postalite | libpostal |
|---|---|---|
| Install size, with the model | 11.7 MB | 2,003.5 MB |
| Peak memory | 65.1 MB | 2,651.8 MB |
| Median time per address, one thread | 0.007 ms | 0.033 ms |
| F1 on the clean sets, mean of the ten countries | 0.998 | 0.958 |
| F1 on the messy sets (typed variants), mean of the ten countries | 0.990 | 0.939 |

Measured 2026-12-09 on Apple M3 Ultra: [bench/results/2026-12-09-m3-ultra.json](bench/results/2026-12-09-m3-ultra.json). The test addresses are real, but their text is written from the address data in layouts close to postalite's training data, not typed by people, so these numbers favour postalite. Every country, usaddress and deepparse, the caveats and how to rerun: [BENCHMARK.md](BENCHMARK.md).
<!-- benchmark:end -->

## Install

```sh
pip install postalite   # Python
npm install postalite   # Node and the browser
```

Prebuilt wheels for Linux (x64 and arm64, glibc and musl), macOS (Intel and Apple) and Windows
x64, for every Python from 3.9 up: no compiler, no data download, the model is inside. Other
platforms build from the source package with a Rust toolchain.

The npm package carries a native binary for the same seven platforms (Node 18 and up) and a
WebAssembly build for browsers, Deno, Bun and workers. Both read one compressed model shipped in
the package (2.1 MB); nothing is downloaded at install or run time.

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
r.verdict, round(r.score, 2)
# ('same', 1.0)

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
others: [BENCHMARK.md](BENCHMARK.md).

`match` (libpostal has no equivalent) says `same`, `different` or `unsure`, with a score and the
reasons (`r.reasons`, one per component compared). A different or missing house number, unit or PO box, a different street (including "N"
for "S"), house name or place is never `same`; a street or town name that only nearly agrees
("Hill St" and "Mill St") is at most `unsure`, though two swapped letters are taken as a typo.
`dedupe` groups a list into clusters of the same place, comparing only addresses that share a
postcode, city or street word with the house number, so 100,000 addresses take seconds.

## Use (Node)

```js
const { parseAddress, expandAddress, matchAddresses, dedupe } = require("postalite");
// or: import { parseAddress } from "postalite";

parseAddress("Hauptstraße 5, 10115 Berlin", { country: "de" });
// [["hauptstraße", "road"], ["5", "house_number"], ["10115", "postcode"], ["berlin", "city"]]

expandAddress("123 Main St");  // ["123 main street", "123 main saint"]

matchAddresses("500 N Michigan Ave Apt 4B, Chicago, IL 60611",
               "500 North Michigan Avenue #4b, Chicago IL 60611").verdict;
// "same"

dedupe(["10 Downing Street, London, SW1A 2AA", "10 downing st london sw1a2aa"]);  // [[0, 1]]
```

The functions are synchronous and give the same results as the Python package. A match result
has `verdict`, `score` and `reasons` (`[{ component, outcome, left, right }]`); match options are
`country`, `sameThreshold` and `differentThreshold`. Types are included.

## Use (browser, Deno, workers)

```js
import { init, parseAddress } from "postalite/wasm";

await init();  // loads the module and the model from beside index.js, once
parseAddress("Flat 3, 12 High Street, Cambridge, CB2 1TN");
// [["flat 3", "unit"], ["12", "house_number"], ["high street", "road"],
//  ["cambridge", "city"], ["cb2 1tn", "postcode"]]
```

`init()` loads the WebAssembly module (0.5 MB, 0.17 MB compressed) and the model (2.1 MB); the
first load is about 2.3 MB over the wire. To serve the files from elsewhere, pass
`init({ model: url, wasm: url })`; bytes work too. Calls made before `init()` finishes throw an
error that says so. Where WebAssembly can't be compiled from bytes (Cloudflare Workers), import
the module and pass it: `import wasm from "postalite/wasm/postalite_wasm_bg.wasm"`, then
`init({ wasm, model: url })`; `postalite/wasm/parser.bin.gz` is exported for bundlers that copy
assets. Bundlers and Deno also resolve plain `"postalite"` to this build; the Node
build has an `init()` that resolves at once, so `await init()` code runs on both.

`demo/` is a one-page demo (parse, expand, match) built on it: `make check-js` assembles it in
`site/`, and after one visit it keeps working offline.

## Coming from libpostal (pypostal)

Change the import; the calls stay the same:

```python
# from postal.parser import parse_address
# from postal.expand import expand_address
from postalite.compat.expand import expand_address
from postalite.compat.parser import parse_address

parse_address("10 Downing Street, London SW1A 2AA")
# [('10', 'house_number'), ('downing street', 'road'), ('london', 'city'), ('sw1a 2aa', 'postcode')]
```

What differs, and every pypostal and node-postal function with what replaces it:
[Moving from libpostal](docs/migrating-from-libpostal.md).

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

## Documentation

- [API reference](docs/api.md): Python, command line, Node and WebAssembly
- [Moving from libpostal](docs/migrating-from-libpostal.md)
- [Benchmark](BENCHMARK.md): every country, every tool, and how to rerun it
- [Contributing](CONTRIBUTING.md) and [adding a country](docs/adding-a-country.md)
- [Security](SECURITY.md): reporting a vulnerability privately

## Develop

Requirements: Rust (stable), [uv](https://docs.astral.sh/uv/), GNU make.

```sh
make check   # format, lint, types and tests for every layer
make wheels  # every release wheel, cross-built (rustup targets, ziglang, cargo-xwin)
make check-js  # Node binding, WebAssembly build, demo and their tests (Node 18+, wasm-bindgen)
```

CI (`.github/workflows/release.yml` and `node.yml`) builds the same wheels and npm binaries and
installs each into a clean environment on its own OS.

## License

Apache-2.0. See `LICENSE` and `NOTICE` (which lists every bundled data source).
