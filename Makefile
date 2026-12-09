# One command checks every layer: `make check`. Run from the repo root.
.PHONY: check rust python bench train-data train-parser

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
# heavy-work machine: make bench PYTHON=~/postalite-work/venv/bin/python BENCH_ARGS="--label m3-ultra"
PYTHON ?= uv run --no-sync python
bench:
	$(PYTHON) -m bench.run $(BENCH_ARGS)

# Training data (training/README.md). Heavy: run on the heavy-work machine with the bench venv.
train-data:
	$(PYTHON) -m training.make_data $(TRAIN_ARGS)

# Parser model from the training data, bundled into the core (training/train_parser.py).
train-parser:
	$(PYTHON) -m training.train_parser $(TRAIN_ARGS)
