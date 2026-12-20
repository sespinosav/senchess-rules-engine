# Sanchess Rules Engine · generator benchmarks

## 0.4 same-machine run

[Raw observations](perft-0.4.csv) · [Current results](../README.md#how-fast-is-the-generator)

The 0.4 driver was compiled from tools/perft/sanchess.rs for the native CPU and compared with the same pinned competitor executables as the prior final run. The harness shuffled process order with seed 478 and checked all 216 measured leaf counts. The previous release tables below give historical context. Clock settlement, game outcomes, claim lists and the HTTP adapter are not executed by perft. Scheduling changes between runs make within-run comparisons more useful than absolute differences across releases.

## 0.2 historical performance report

Measured 20 December 2026. [Raw perft timings](perft.csv) · [Browser samples](browser.csv) · [Architecture](architecture.md)

## Same-machine comparison

Perft counts every legal leaf at a fixed depth. Higher values mean more leaves per second. These tests use a single worker in each implementation on the same ARM64 Mac, which reports Apple A18 Pro. They measure legal move generation. A search engine also evaluates positions and prunes branches. This comparison gives no Elo estimate.

**Median millions of legal leaves per second**

| Implementation | Start D5 | Kiwipete D4 | Endgame D6 | Promotion D5 |
|---|---:|---:|---:|---:|
| GigaChess | 290.4 | 400.4 | 290.0 | 350.6 |
| Senchess 0.2 | 144.8 | 226.7 | 188.3 | 231.1 |
| Stockfish | 106.9 | 113.1 | 76.0 | 69.4 |
| Disservin | 105.1 | 132.9 | 88.1 | 102.8 |
| Ethereal | 14.7 | 15.9 | 15.2 | 8.0 |
| Senchess 0.1 | 21.3 | 15.2 | 10.4 | 16.2 |

### Repeatability

The table above uses the final rebuild, with the flags in the checked-in build script. A separate [earlier complete run](perft-initial.csv) on the same machine produced the following medians.

| Implementation | Start D5 | Kiwipete D4 | Endgame D6 | Promotion D5 |
|---|---:|---:|---:|---:|
| GigaChess | 681.8 | 1032.2 | 617.7 | 859.9 |
| Senchess 0.2 | 347.1 | 605.3 | 348.2 | 489.5 |
| Stockfish | 184.9 | 237.1 | 149.2 | 199.8 |
| Disservin | 249.3 | 302.5 | 232.1 | 288.8 |
| Ethereal | 24.8 | 26.0 | 27.4 | 24.2 |
| Senchess 0.1 | 35.8 | 35.0 | 31.6 | 35.4 |

The earlier run used the same move-generation algorithm before the coordinate formatter and replay buffer cleanup. It defined USE_NEON rather than USE_NEON=8 and omitted USE_NEON_DOTPROD in the Stockfish driver. The second run coincided with higher system load. Scheduling noise and build differences prevent attributing differences between the two runs to one cause. Compare implementations within a run. The robust finding is that the new generator was ahead of the original and Stockfish on these fixtures, with GigaChess faster overall. These numbers are not a speed record.


Each implementation had to return exactly 4,865,609, 4,085,603, 11,030,083 and 15,833,292 leaves respectively. See [positions and harness](../tools/perft/compare.py). Start emphasizes ordinary moves, Kiwipete castling and pins, the endgame king mobility and en passant, and the last fixture checks and promotion.

**How to read the ranking.** Stockfish and Ethereal are chess engines. GigaChess and Disservin are high-performance rules libraries. Stockfish ran its upstream perft template with root printing disabled. Ethereal ran the native UCI perft command, which makes and unmakes every leaf. Disservin used its move generator and reversible board with a bulk leaf count. GigaChess used Board::perft. Senchess now counts legal destination bits at the last level. These techniques do different amounts of work to produce the same result. Each program runs separately from the production code.

### Method

- Rust 1.100.1 and Apple Clang 21.0.0, native target, optimization level 3 and link-time optimization. No parallel tree splitting, hash memoization or NNUE evaluation.
- One persistent process per implementation. One driver sends a position and depth to a single process at a time. The timer includes pipes, parsing and the numeric reply. Program startup and builds are excluded. Ethereal receives two UCI commands.
- One warm-up suite and nine measured suites per implementation. Engine order shuffled each round with seed 478. All 216 timed answers checked. The harness stops at the first mismatch. Timings are wall clock on a shared desktop with dynamic CPU scheduling. No CPU affinity, frequency lock or claim of universal rankings.
- The comparison is for these revisions and workloads. In particular, Stockfish's search speed and GigaChess's published benchmarks on other CPUs cannot be inferred from this table.

### Bottlenecks removed

A counter-instrumented v0.1 run of the starting tree at depth five built **5,087,587 candidate boards** and made **2,972,932 child king-safety checks**. The counters were excluded from timed builds. The old path also materialized a child just to count a leaf.

1. Compute the squares between aligned endpoints at compile time (32 KiB). For each opposing slider on a king ray, no blockers means capture or interpose, one friendly blocker means a pin. Intersect evasion masks across checkers. The legality of en passant still uses the resulting board.
2. Emit a destination mask per origin. With three or more candidate king destinations, build the enemy attack union once with the king removed. For one or two, test just those squares. Castling checks transit and destination.
3. At the final level count bits. Generate unpinned pawn pushes and captures by direction in parallel when no en passant target exists. Preserve distinct captures onto the same square and count all four promotion choices. The real API still enumerates individual moves.
4. Reuse two legal-move buffers across replay, write coordinates directly into one string, and discard impossible repetition history after a capture, pawn move or castling-rights change.

Correctness gates included twelve Rust tests, six published perft positions, randomized bulk-count versus enumeration checks, and 9,198 seeded positions compared with an independent python-chess process. No benchmark engine is a runtime dependency.

## Latency on engine.senchess.io

The earlier 128 ms figure was an HTTPS round trip. Most of that delay is outside the Rust move operation. Three fresh Chromium pages played the same ten plies each, including castling. Each destination was triggered programmatically in the page. Timings below are median / nearest-rank p95 in milliseconds.

| Boundary | v0.1 | v0.2 |
|---|---:|---:|
| First animation frame with moved piece | 111.2 / 128.4 | 7.95 / 13.0 |
| First frame with confirmation | 111.2 / 128.4 | 109.3 / 121.0 |
| Fetch through JSON read, rounded by board | 102 / 124 | 98 / 110 |

The board previews only a previously listed legal move, prevents a second submission until confirmation and reverts on failure. A [requestAnimationFrame callback](https://developer.mozilla.org/en-US/docs/Web/API/Window/requestAnimationFrame) runs before repaint. This is a proxy for visible responsiveness, excluding hardware input and display scan-out. The network samples are small and were taken at different times. The modest round-trip difference is inconclusive.

In a separate repeated Nf3 probe over a reused HTTPS connection, the deployed v0.2 median was 1.41 µs for the final move, 33.36 µs for the rules including replay and 108.81 ms end to end. WebSocket measured 126.83 ms end to end. The first HTTPS call took 516 ms. Neither transport consistently wins across runs. To reduce confirmation time, first measure several player regions and compare a nearby regional endpoint against us-east-1. An immediate preview cannot remove network travel.

## Reproduce

Use a separate directory outside the rules repository. Clone these projects into the indicated subdirectories and check out the exact revisions. Follow each project's license if distributing binaries. The drivers build locally and do not copy upstream source into the product.

| Directory | Revision |
|---|---|
| sf | [Stockfish a7af0dc](https://github.com/official-stockfish/Stockfish/tree/a7af0dc93bb5091a3b9096d169a8877c2a49383d) |
| eth | [Ethereal 0e47e9b](https://github.com/AndyGrant/Ethereal/tree/0e47e9b67f345c75eb965d9fb3e2493b6a11d09a) |
| dis | [Disservin 513c5e8](https://github.com/Disservin/chess-library/tree/513c5e872fa3738501bbcfef10b84ee2f35de5ff) |
| giga | [GigaChess b312bb8](https://github.com/itshak/gigachess-rs/tree/b312bb8085ddbd59c9a16fe5e498609667ae028c) |

From the project root with the v0.1.0 tag available, set BENCH to the absolute directory containing those checkouts. The [build script](../tools/perft/build.sh) targets Apple ARM64.

```sh
ROOT=$PWD
sh tools/perft/build.sh "$BENCH"
(cd "$BENCH" && python3 "$ROOT/tools/perft/compare.py") > results.csv
python3 tools/perft/report.py results.csv
export ENGINE_URL=https://engine.senchess.io
export ENGINE_WS=wss://4tfufg45ud.execute-api.us-east-1.amazonaws.com/live
python tests/latency.py
python tests/preview.py
python tests/network.py
```

Run the latency script against each deployed version to compare releases. Reusing the current endpoint alone measures the current build.
