#!/bin/bash
# Sets up the benchmark on the heavy-work machine, entirely inside one folder (default ~/postalite-work):
# GNU m4 and autotools, libpostal 1.1 with its model data, and a venv with bench/requirements.txt.
# Nothing is installed globally. Runs at low priority.
set -euo pipefail
W=${POSTALITE_WORK:-~/postalite-work}; T=$W/tools
REPO=$(cd "$(dirname "$0")/.." && pwd)
LIBPOSTAL_COMMIT=25099c506612b34b23b1bfe286ca6321fcf06f35
export PATH=$T/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
export TMPDIR=$W/tmp UV_CACHE_DIR=$W/.uv-cache UV_PYTHON_INSTALL_DIR=$W/.uv-python
mkdir -p "$T/src" "$TMPDIR"

build() { # gnu-dir name-version binary
  local dir=$1 p=$2 bin=$3
  [ -x "$T/bin/$bin" ] && return 0
  cd "$T/src"
  curl -sSfLO "https://ftp.gnu.org/gnu/$dir/$p.tar.gz"
  rm -rf "$p"; tar xzf "$p.tar.gz"; cd "$p"
  ./configure -q --prefix="$T"
  nice -n 15 make -s -j4
  make -s install
  [ -x "$T/bin/$bin" ] || { echo "BUILD-FAILED $p"; exit 1; }
}
build m4 m4-1.4.19 m4
build autoconf autoconf-2.72 autoreconf
build automake automake-1.17 automake
build libtool libtool-2.5.4 libtoolize

if [ ! -f "$W/libpostal/include/libpostal/libpostal.h" ]; then
  [ -d "$W/libpostal-src" ] || git clone -q https://github.com/openvenues/libpostal "$W/libpostal-src"
  cd "$W/libpostal-src"; git checkout -q "$LIBPOSTAL_COMMIT"
  ./bootstrap.sh
  ./configure -q --prefix="$W/libpostal" --datadir="$W/libpostal-data" --disable-sse2
  nice -n 15 make -s -j4
  make -s install
fi

[ -d "$W/venv" ] || uv venv -q --python 3.12 "$W/venv"
export VIRTUAL_ENV=$W/venv
export CFLAGS="-I$W/libpostal/include" LDFLAGS="-L$W/libpostal/lib -Wl,-rpath,$W/libpostal/lib"
nice -n 15 uv pip install -q -r "$REPO/bench/requirements.txt"
echo "SETUP-DONE. Run from $REPO:"
echo "  BENCH_LIBPOSTAL_PREFIX=$W/libpostal BENCH_LIBPOSTAL_DATA=$W/libpostal-data BENCH_DEEPPARSE_CACHE=$W/cache/deepparse \\"
echo "  nice -n 15 make bench PYTHON=$W/venv/bin/python BENCH_ARGS='--label m3-ultra'"
