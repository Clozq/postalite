# Moving from libpostal

postalite answers the two questions most libpostal users ask, *what are the parts of this address?*
and *what are its normalized forms?*: in Python with the same function names and return shapes, in
Node with camel-case names and the shapes listed below. It needs no 2 GB model download and no C
library. This page lists every function of pypostal (libpostal's Python binding, `postal` 1.1) and
of node-postal, and what to use instead.

## The one-line switch (Python)

```python
# before
from postal.parser import parse_address
from postal.expand import expand_address

# after
from postalite.compat.parser import parse_address
from postalite.compat.expand import expand_address
```

The calls stay the same. `parse_address` returns `[(value, label)]` and `expand_address` returns
`[str]`. Every keyword pypostal accepts is accepted. The `ADDRESS_*` component flags are importable
from `postalite.compat.expand`, and options postalite does not implement are listed in
`postalite.compat.expand.IGNORED_OPTIONS` and ignored. New code can use the top-level functions:
`postalite.parse_address`, `postalite.expand_address`.

## What differs

- **Countries.** Parsing is trained for the US, GB, Canada, Australia, India, Germany, France,
  Spain, Italy and Brazil. Addresses from other countries get a best-effort parse; libpostal covers
  the world.
- **Labels.** postalite uses ten of libpostal's label names: `house`, `house_number`, `road`,
  `unit`, `po_box`, `suburb`, `city`, `state`, `postcode` and `country`. libpostal's others (`level`,
  `staircase`, `entrance`, `category`, `near`, `island`, `city_district`, `state_district`,
  `country_region`, `world_region`) are never produced.
- **Normalizing.** `expand_address` cleans text one way (Unicode form, lower case, accents
  stripped); its text options are accepted and ignored. Abbreviations expand from the English
  dictionary only, and short connecting words before another word ("de", "la", "el") stay as
  written, so other languages' names are kept. Number words are not turned into digits ("Quatre
  vingt douze" stays words where libpostal gives "92").
- **Speed and size.** See [BENCHMARK.md](../BENCHMARK.md).

## pypostal, function by function

| pypostal | postalite |
|---|---|
| `postal.parser.parse_address(address, language=None, country=None)` | `postalite.compat.parser.parse_address`, same signature; or `postalite.parse_address(address, country=None)` |
| `postal.expand.expand_address(address, languages=None, **options)` | `postalite.compat.expand.expand_address`, same signature; or `postalite.expand_address(address, languages=None)` |
| `postal.expand.expand_address_root(address, ...)` | No equivalent. Use `expand_address`; to compare two addresses, use `postalite.match(a, b)`, which already ignores street-type and abbreviation differences |
| `postal.normalize.normalize_string(s, string_options)` | No equivalent. `expand_address(s)[0]` gives the normalized form postalite compares on (lower case, accents stripped, abbreviations spelled out) |
| `postal.normalize.normalized_tokens(s, ...)` | No equivalent. Split `expand_address(s)[0]` on spaces; token types are not reported |
| `postal.normalize.remove_parens(tokens)` | No equivalent; parenthesised text is kept |
| `postal.tokenize.tokenize(s)` | No equivalent; postalite does not expose its tokenizer or token types (`postal.token_types`) |
| `postal.near_dupe.near_dupe_hashes(labels, values, ...)` | `postalite.dedupe(addresses)`: groups a whole list into clusters of the same place, with its own blocking, instead of returning hashes for you to index |
| `postal.near_dupe.name_hashes(name, ...)` | No equivalent; place and business names are out of scope |
| `postal.dedupe.is_house_number_duplicate(a, b)` | `postalite.match(a, b)`: the `house_number` reason's outcome (`agree`, `similar`, `differ`, `one_sided`); a differing number makes the verdict `different` |
| `postal.dedupe.is_street_duplicate(a, b)` | `match(a, b)`, the `road` reason |
| `postal.dedupe.is_street_duplicate_fuzzy(tokens_a, scores_a, tokens_b, scores_b)` | `match(a, b)`, the `road` reason: `similar` when the names nearly agree |
| `postal.dedupe.is_unit_duplicate(a, b)` | `match(a, b)`, the `unit` reason |
| `postal.dedupe.is_floor_duplicate(a, b)` | No equivalent: postalite has no `level` label, so floors are not compared on their own |
| `postal.dedupe.is_po_box_duplicate(a, b)` | `match(a, b)`, the `po_box` reason |
| `postal.dedupe.is_postal_code_duplicate(a, b)` | `match(a, b)`, the `postcode` reason |
| `postal.dedupe.is_toponym_duplicate(a, b)` | `match(a, b)`, the `city`, `suburb` and `state` reasons |
| `postal.dedupe.is_name_duplicate(a, b)` | `match(a, b)`, the `house` reason (a house or building name); business names are out of scope |
| `postal.dedupe.is_name_duplicate_fuzzy(...)` | As `is_name_duplicate`: `similar` when the names nearly agree |
| `postal.dedupe.place_languages(labels, values)` | No equivalent; postalite does not guess languages |
| `postal.utils.encoding.safe_decode` / `safe_encode` | Not needed: postalite takes and returns `str` |

libpostal's `duplicate_status` values map roughly onto match outcomes: `EXACT_DUPLICATE` →
`agree`, `LIKELY_DUPLICATE` → `similar`, `NON_DUPLICATE` → `differ`, and
`POSSIBLE_DUPLICATE_NEEDS_REVIEW` → an `unsure` verdict for the whole address.

## node-postal

| node-postal | postalite (npm) |
|---|---|
| `postal.parser.parse_address(address)` → `[{component, value}]` | `parseAddress(address, {country?})` → `[[value, label]]`, in input order |
| `postal.expand.expand_address(address, {languages?})` → `[string]` | `expandAddress(address, {languages?})` → `[string]` |

```js
// before
const postal = require("node-postal");
postal.parser.parse_address("10 Downing St, London SW1A 2AA");

// after
const { parseAddress } = require("postalite");
parseAddress("10 Downing St, London SW1A 2AA");
```

node-postal builds against a libpostal you install yourself. postalite's npm package carries
prebuilt binaries for Linux, macOS and Windows, and runs in browsers and edge runtimes through `postalite/wasm` (see
[the API reference](api.md)).
