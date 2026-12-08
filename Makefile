# One command checks every layer: `make check`. Run from the repo root.
.PHONY: check rust python bench

check: rust python

rust:
	cargo fmt --all --check
	cargo clippy --workspace --all-targets -- -D warnings
	cargo test --workspace --exclude postalite-python --quiet

python:
	uv sync --quiet
	uv run --no-sync maturin develop --uv --quiet
	uv run --no-sync ruff check .
	uv run --no-sync ruff format --check .
	uv run --no-sync mypy
	uv run --no-sync pytest -q

# Benchmark every installed parser on bench/data (see bench/README.md). Heavy tools run on the
# heavy-work machine: make bench PYTHON=~/postalite-work/venv/bin/python BENCH_ARGS="--label m3ultra2"
PYTHON ?= uv run --no-sync python
bench:
	$(PYTHON) -m bench.run $(BENCH_ARGS)
