#!/bin/sh
# Apple ARM64. Run from the Senchess root. Supply an isolated destination
# with the four pinned competitor checkouts, as described in benchmarks.md.
set -eu
ROOT=$PWD
OUT=${1:?provide the absolute path of the benchmark directory}
SRC=$ROOT/tools/perft
mkdir -p "$OUT/v1/src" "$OUT/v1/tools/perft"
git show v0.1.0:src/rules.rs >"$OUT/v1/src/rules.rs"
cp "$SRC/senchess.rs" "$OUT/v1/tools/perft/"
mkdir -p "$OUT/v05/tools/perft"
git archive v0.5.0 src/rules.rs src/rules | tar -x -C "$OUT/v05"
cp "$SRC/senchess.rs" "$OUT/v05/tools/perft/"
cd "$OUT"
rustc --edition=2024 -C target-cpu=native -O -C lto v05/tools/perft/senchess.rs -o previous
rustc --edition=2024 -C target-cpu=native -O -C lto "$SRC/uncached.rs" -o uncached
rustc --edition=2024 -C target-cpu=native -O -C lto v1/tools/perft/senchess.rs -o original
rustc --edition=2024 -C target-cpu=native -O -C lto "$SRC/senchess.rs" -o senchess
(cd sf/src && clang++ -std=c++17 -mcpu=native -O3 -flto -DNDEBUG -DIS_64BIT -DUSE_POPCNT -DUSE_NEON=8 -DUSE_NEON_DOTPROD -I. "$SRC/stockfish.cpp" position.cpp movegen.cpp bitboard.cpp attacks.cpp -Wl,-dead_strip -o "$OUT/sf-perft")
(cd eth/src && clang -mcpu=native -O3 -DNDEBUG -flto -DUSE_NNUE=0 -std=gnu11 ./*.c pyrrhic/tbprobe.c -lpthread -lm -o "$OUT/eth-perft")
clang++ -std=c++17 -mcpu=native -O3 -flto -DNDEBUG -Idis/include "$SRC/disservin.cpp" -o dis-perft
cd giga
RUSTFLAGS="-C target-cpu=native" cargo build --release --lib --locked
ARRAYVEC=$(find target/release -name 'libarrayvec*.rlib' | head -1)
rustc --edition 2024 -O -C target-cpu=native -C lto -C panic=abort --extern gigachess=target/release/libgigachess.rlib -L dependency="$(dirname "$ARRAYVEC")" "$SRC/giga.rs" -o "$OUT/giga-perft"
