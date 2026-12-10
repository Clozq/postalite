# Changelog

## 0.1.0 - 2026-12-09

The first release.

- `parse_address` for ten countries (US, GB, CA, AU, IN, DE, FR, ES, IT, BR) from one 10.5 MB model,
  with an optional country hint.
- `expand_address`: normalized forms of an address (street types, directions and other abbreviations).
- `match(a, b)` with a verdict, a score and reasons per component, and `dedupe` for whole lists.
- `postalite.compat`: pypostal's `postal.parser` and `postal.expand` with the same calls, so moving
  from libpostal is a one-line import change.
- A command line: `postalite parse`, `expand` and `match`, on arguments or a CSV file.
- Python wheels for Linux (glibc and musl), macOS and Windows; no compiler and no model download.
- An npm package with prebuilt Node binaries and a WebAssembly build for browsers, Deno and workers,
  and an offline demo page.
- BENCHMARK.md: accuracy, size and speed against libpostal, usaddress and deepparse, generated from
  committed result files and reproducible with `make bench`.
