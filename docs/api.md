# API reference

The same four operations in every package: **parse**, **expand**, **match** and **dedupe**. All of
them run the same Rust core, so their results are identical. Labels are libpostal's: `house`,
`house_number`, `road`, `unit`, `po_box`, `suburb`, `city`, `state`, `postcode`, `country`.

A country hint is an ISO 3166 alpha-2 code in any case (`"us"`, `"GB"`). It helps for the ten
launch countries (US, GB, CA, AU, IN, DE, FR, ES, IT, BR) and is ignored otherwise; without one the
format is detected. Empty or garbage input gives an empty result, never an error.

## Python

```python
import postalite
```

### `parse_address(address, language=None, country=None) -> list[tuple[str, str]]`

The labelled parts of `address` in input order, as `(value, label)` pairs, lower-cased.
A dash standing alone between spaces separates words like a space ("Mallet - PR" gives city
`mallet`, state `pr`); inside one part it is kept as typed ("25 - 27" stays one house number).
`language` is accepted for libpostal compatibility and unused.

```python
postalite.parse_address("10 Downing Street, London SW1A 2AA", country="gb")
# [('10', 'house_number'), ('downing street', 'road'), ('london', 'city'), ('sw1a 2aa', 'postcode')]
```

### `expand_address(text, languages=None) -> list[str]`

Normalized forms of `text`, the most likely first, at most 16: Unicode form, lower case, accents
stripped, abbreviations spelled out ("St" gives both "street" and "saint"). `languages` (ISO
codes) is accepted; the English dictionaries are always used.

```python
postalite.expand_address("123 Main St")
# ['123 main street', '123 main saint']
```

### `match(a, b, country=None, same_threshold=None, different_threshold=None) -> MatchResult`

Are `a` and `b` the same place? `match_addresses` is the same function. The verdict is `"same"`,
`"different"` or `"unsure"`:

- A house number, unit or PO box that differs, or is on one side only, means `"different"`.
- So does a clearly different road, house name (when there is no number) or place.
- A name that only nearly agrees is at most `"unsure"`; two swapped letters count as a typo.
- Otherwise the score decides: `same_threshold` defaults to 0.70 and `different_threshold` to 0.5.

`MatchResult` has `verdict: str`, `score: float` (0 to 1) and `reasons: list[tuple[str, str, str,
str]]`, one `(component, outcome, left, right)` per compared component. Outcome is `"agree"`,
`"similar"`, `"differ"` or `"one_sided"`.

```python
r = postalite.match(
    "500 N Michigan Ave Apt 4B, Chicago, IL 60611",
    "500 North Michigan Avenue #4b, Chicago IL 60611",
)
r.verdict, r.score
# ('same', 1.0)
```

### `dedupe(addresses, country=None, same_threshold=None, different_threshold=None) -> list[list[int]]`

Groups `addresses` into clusters of the same place (verdict `"same"`), as lists of indices in
input order. Only addresses that share a postcode, city or street word with the house number are
compared, so 100,000 addresses take about two seconds.

```python
postalite.dedupe(
    ["10 Downing St, London SW1A 2AA", "12 High St, Cambridge", "10 downing street london sw1a2aa"]
)
# [[0, 2], [1]]
```

### `normalize_whitespace(text) -> str`

`text` with runs of whitespace collapsed to one space and the ends trimmed.

```python
postalite.normalize_whitespace("  10   Downing\tSt  ")
# '10 Downing St'
```

### `__version__`

The package version, the same in every package.

### `postalite.compat`

`postalite.compat.parser.parse_address` and `postalite.compat.expand.expand_address` take
pypostal's arguments, so code written for libpostal only changes its import.
`postalite.compat.expand` also holds the `ADDRESS_*` flags and `IGNORED_OPTIONS`. See
[Moving from libpostal](migrating-from-libpostal.md).

## Command line

```sh
postalite parse  [ADDRESS ...] [--csv FILE] [--column NAME] [--country CC] [--encoding ENC] [--out FILE]
postalite expand [ADDRESS ...] [--csv FILE] [--column NAME] [--encoding ENC] [--out FILE]
postalite match  [A B ...]     [--csv FILE] [--columns A B] [--country CC] [--encoding ENC] [--out FILE]
```

The output is CSV. It has the input columns, then one column per label (`parse`), `expansions`
joined with `|` (`expand`), or `verdict` and `score` (`match`). `--csv -` or no addresses at all
reads a CSV from stdin. A file with one column (two for `match`) needs no `--column`. The default
encoding is UTF-8, with or without a BOM. Errors print one line and exit with status 2.
`python -m postalite` is the same command.

## Node

```js
const { parseAddress, expandAddress, matchAddresses, dedupe } = require("postalite");
// or: import { parseAddress } from "postalite";
```

The model loads on `require`, and every function is synchronous.

| Function | Returns |
|---|---|
| `parseAddress(address, { country?, language? })` | `[value, label][]` |
| `expandAddress(address, { languages? })` | `string[]` |
| `matchAddresses(a, b, { country?, sameThreshold?, differentThreshold? })` | `{ verdict, score, reasons: [{ component, outcome, left, right }] }` |
| `dedupe(addresses, { country?, sameThreshold?, differentThreshold? })` | `number[][]` |
| `version()` | `string` |
| `init()` | a promise that resolves at once (so code written for the WebAssembly build runs here) |
| `isReady()` | `true` |

Options may be left out, `null` or `undefined`. Types ship with the package.

## WebAssembly (browsers, Deno, workers)

```js
import { init, parseAddress } from "postalite/wasm";
await init();
```

The same functions as Node, once `init()` has finished. Before that, each one throws an error
that says to await `init()`.

- **`init(options?) -> Promise<void>`** loads the WebAssembly module and the model once; later
  calls return the same promise, and a failed load can be retried.
  - `options.model` is the model: a URL or bytes, gzipped or not. By default it is
    `parser.bin.gz` beside the module.
  - `options.wasm` is the module: a URL, bytes or a compiled `WebAssembly.Module`.
  - A URL or bytes passed directly is taken as the model.
- **`isReady() -> boolean`** says whether `init()` has finished.
- **Node:** `init()` with no arguments reads the module and model from the files beside it.
  In Node, the `postalite` package itself (above) is faster and needs no `init()`.
- **Cloudflare Workers:** these can't compile WebAssembly from bytes. Import the module and pass
  it in: `import wasm from "postalite/wasm/postalite_wasm_bg.wasm"`.

Download sizes: the module is 0.5 MB (0.17 MB compressed) and the model 2.1 MB.
