# Contributing to postalite

Thank you for helping. Bug reports with an address that parses wrongly are the most useful thing
you can send. Include the input, what postalite returned and what you expected, and the country.

By taking part you agree to follow the [code of conduct](CODE_OF_CONDUCT.md). Report security
problems privately, as [SECURITY.md](SECURITY.md) explains.

## Set up

You need Rust (stable, via rustup), [uv](https://docs.astral.sh/uv/) and GNU make. For the Node and
WebAssembly packages you also need Node 18 or newer, the `wasm32-unknown-unknown` target and
`wasm-bindgen-cli` (the version in `Cargo.lock`).

```sh
make check      # Rust and Python: format, lint, types, tests
make check-js   # Node binding, WebAssembly build, demo and their tests
```

Both must pass before a pull request is merged; CI runs them too.

## How the code is laid out

| Path | Holds |
|---|---|
| `crates/postalite-core/` | all the logic: normalizer, parser, matcher |
| `bindings/python/`, `bindings/node/`, `bindings/wasm/` | thin wrappers that convert types and call the core |
| `python/postalite/` | the Python package: compat module and command line |
| `tests/golden/` | inputs and expected outputs every binding must match exactly |
| `bench/` | the benchmark: eval sets, runners, results and the report |
| `training/` | the scripts that build training data and train the model (never shipped) |

## Rules the checks enforce

- **Logic lives once, in the core.** If a binding needs an `if` about addresses, the change
  belongs in the core.
- **Same answer everywhere.** A behaviour change comes with golden cases in `tests/golden/`.
- **Deterministic, offline tests.** No network, no clock, fixed seeds.
- **No silent failure.** Empty or garbage input gives an empty result, never an exception.
- **Budgets are tests.** Size (50 MB) and speed (p50 1 ms) are checked by `make bench`.
- **Every data file has provenance:** source, licence and retrieval date, in the file and in
  `NOTICE`.
- **Few dependencies.** Say why in the pull request if you add one.

## Benchmark numbers

Numbers in the README and `BENCHMARK.md` are generated from committed result files by
`python -m bench.report`. Don't edit them by hand; rerun the benchmark instead (BENCHMARK.md,
"Reproduce").

## Adding a country

See [docs/adding-a-country.md](docs/adding-a-country.md). Please open an issue first so the data
source and its licence can be agreed before you build anything.

## Licence

Contributions are accepted under the project's licence, Apache-2.0.
