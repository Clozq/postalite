# postalite

A small, modern address parser, normalizer and matcher that speaks libpostal's API and runs in
Python, Node and the browser.

> Status: early development. Nothing is published yet.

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
```

Both mirror libpostal's (pypostal's) functions and return shapes. Parsing covers ten countries: the
US, GB, Canada, Australia, India, Germany, France, Spain, Italy and Brazil, each in its local format.
`country=` (an ISO code, any case) is an optional hint; without it the format is detected, and an
address from elsewhere still gets a best-effort parse. Accuracy per country, against libpostal and
others: `bench/results/`.

## Develop

Requirements: Rust (stable), [uv](https://docs.astral.sh/uv/), GNU make.

```sh
make check   # format, lint, types and tests for every layer
```

## License

Apache-2.0. See `LICENSE` and `NOTICE` (which lists every bundled data source).
