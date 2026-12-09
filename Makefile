# One command checks every layer: `make check`. Run from the repo root.
.PHONY: check rust python check-js bench train-data train-parser wheels

check: rust python

rust:
	cargo fmt --all --check
	cargo clippy --workspace --all-targets -- -D warnings
	cargo test --workspace --exclude postalite-python --exclude postalite-node --exclude postalite-wasm --quiet

python:
	uv sync --quiet
	uv run --no-sync maturin develop --uv --quiet
	uv run --no-sync ruff check .
	uv run --no-sync ruff format --check .
	uv run --no-sync mypy
	uv run --no-sync pytest -q

# Node and WebAssembly packages (bindings/node): native build, WASM build, demo, then their
# tests (golden cases in both, types, the offline demo). Needs Node 18+, the wasm32 Rust target
# and wasm-bindgen-cli at the version in Cargo.lock; Playwright's Chromium for the demo test.
check-js:
	cd bindings/node && npm ci --no-audit --no-fund
	cd bindings/node && npx napi build --platform --release --js index.js --dts index.d.ts
	node bindings/node/scripts/build-wasm.mjs
	node bindings/node/scripts/build-demo.mjs
	cd bindings/node && npm test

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

# Every release wheel, cross-built on the heavy-work machine (needs the rustup targets, ziglang and
# cargo-xwin; README, "Develop"). CI builds the same set natively.
MATURIN ?= uv run --no-sync maturin
WHEEL_PY ?= uv run --no-sync python
wheels:
	rm -rf dist
	$(MATURIN) build --release --out dist --target universal2-apple-darwin
	$(MATURIN) build --release --out dist --zig --target x86_64-unknown-linux-gnu --compatibility manylinux2014
	$(MATURIN) build --release --out dist --zig --target aarch64-unknown-linux-gnu --compatibility manylinux2014
	$(MATURIN) build --release --out dist --zig --target x86_64-unknown-linux-musl --compatibility musllinux_1_2
	$(MATURIN) build --release --out dist --zig --target aarch64-unknown-linux-musl --compatibility musllinux_1_2
	$(MATURIN) build --release --out dist --target x86_64-pc-windows-msvc
	$(MATURIN) sdist --out dist
	$(WHEEL_PY) scripts/check_wheels.py dist --expect macosx manylinux2014_x86_64 manylinux2014_aarch64 musllinux_1_2_x86_64 musllinux_1_2_aarch64 win_amd64
