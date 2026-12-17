#!/usr/bin/env bash
# Regenerates every number, table and figure:  bash run.sh
set -euo pipefail
cd "$(dirname "$0")"
python3 scripts/prepare.py
[ -d rapidfuzz-cpp ] || git clone -q --depth 1 --branch v3.0.5 https://github.com/rapidfuzz/rapidfuzz-cpp.git
CXX=${CXX:-g++}
FLAGS="-std=c++17 -O3 -DNDEBUG"
mkdir -p results
"$CXX" $FLAGS -Irapidfuzz-cpp src/benchmark.cpp -o benchmark
{ "$CXX" --version | head -1; echo "flags: $FLAGS"; uname -sr; lscpu | grep -E 'Model name|^CPU\(s\)|L1d|L2|L3' || true; free -h | head -2; echo "rapidfuzz-cpp $(git -C rapidfuzz-cpp rev-parse HEAD)"; } > results/environment.txt
for n in 1000 4000 16000 64000 256000; do ./benchmark data results "$n"; done
python3 scripts/analyze.py
echo "Done. Upload the paper/ folder to Overleaf; rebuild slides with: python3 slides/make_slides.py"
