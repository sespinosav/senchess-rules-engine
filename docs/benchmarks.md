# Senchess Rules Engine · generator benchmarks

## Seven positions

[Leaderboard](diagrams/leaderboard.svg) · [Individual charts](diagrams/fixtures.svg) · [Raw measurements](perft-1.0.csv) · [Runner and FENs](../tools/perft/compare.py)

20 December 2026. One Apple A18 Pro host, native ARM64, one active worker. Nine timed rounds after one warm-up, shuffled engine order with seed 478. Each process stayed open. Pipe round trips include parsing and output. The runner rejects an incorrect reference leaf count before recording a sample. All 441 timed counts matched. No answers survive across requests.

The main ranking uses the geometric mean of seven medians, giving each case equal weight. Throughput is in millions of legal leaves per second. The last two columns are internal controls and stay outside the five-engine ranking. GigaChess was the fastest external implementation in each test.

| Case | **Senchess 1.0** | GigaChess | Lead | Senchess 0.5 | 1.0 without cache |
|---|---:|---:|---:|---:|---:|
| Opening · D5 | **1,207.9** | 857.2 | +40.9% | 923.9 | 826.7 |
| Kiwipete · D4 | **1,510.4** | 1,315.2 | +14.8% | 1,402.9 | 1,399.9 |
| Endgame · D6 | **1,388.7** | 781.5 | +77.7% | 1,174.8 | 779.8 |
| Promotion · D5 | **1,205.8** | 1,059.2 | +13.8% | 1,175.2 | 1,180.7 |
| Tactics · D4 | **1,197.9** | 1,090.6 | +9.8% | 1,181.0 | 1,186.1 |
| Middlegame · D4 | **1,538.8** | 1,362.4 | +12.9% | 1,476.2 | 1,636.8 |
| Opening · D6 | **1,492.3** | 829.3 | +80.0% | 958.3 | 858.4 |

The opening and deeper opening use the same FEN. For D4 the default and uncached algorithms are identical. Differences between those binaries on D4, including the higher uncached middlegame number, illustrate process and code-layout variability. These results support a lead in this run only. Caching helps some trees, and the competing implementations use different optimizations. Compare the uncached control when studying move generation alone.

## Local capacity

![Native session latency](diagrams/capacity.svg)

[Raw data](capacity.csv) · [Workload](../examples/capacity.rs) · [macOS RSS collector](../tools/capacity.py)

| Resident games | Moves | Moves/s | p50 µs | p95 µs | p99 µs | Peak RSS MiB |
|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | 10,000 | 274,412 | 12.04 | 19.42 | 23.04 | 4.12 |
| 10,000 | 100,000 | 375,472 | 8.17 | 15.88 | 18.21 | 13.34 |
| 100,000 | 1,000,000 | 384,824 | 8.38 | 14.54 | 16.75 | 101.16 |

Four local workers each process one move at a time over their share of live FEN and repetition checkpoints. Each board receives the same ten supplied opening plies. The timer includes JSON conversion and the updated checkpoint. Total RSS includes the process, stored boards and timing vectors. This is a single run per size. It excludes Lambda, Python, the full stored history, transport and signature work. A resident board is different from an in-flight request. The AWS stages remain rate limited and no 100,000-client production test was run.

Run `cargo build --release --example capacity` then `python3 tools/capacity.py` on macOS.

## Production latency

[30 browser observations](browser-1.0.csv) · [Browser runner](../tests/latency.py) · [Network runner](../tests/network.py)

| Boundary | p50 | p95 |
|---|---:|---:|
| Last submitted move, warm HTTPS | 1.268 µs | 1.535 µs |
| Stateless rules including replay | 36.057 µs | 47.294 µs |
| Stateless HTTPS round trip | 106.391 ms | 115.206 ms |
| Stateless WebSocket round trip | 112.972 ms | 122.359 ms |
| First browser preview frame | 11.05 ms | 31.2 ms |
| Board HTTP confirmation | 142 ms | 159 ms |
| First confirmed board frame | 147.55 ms | 169.1 ms |

The network probe ran 30 warm calls per transport after one excluded observation. The first HTTPS call took 358 ms. The stateful board used three Chromium contexts and ten plies each. requestAnimationFrame measures a callback before paint. The earlier 0.5 preview and HTTP medians were 5.4 and 140 ms. The 1.0 sample misses the sub-5 ms preview, sub-1 µs submitted move and sub-80 ms confirmation goals. No reduction in end-to-end latency is established. A regional comparison with identical clients and request traces is still needed.

## Independent correctness checks

The [streaming oracle](../tools/perft/corpus.cpp) produced 2,000,000 sampled positions with seed 478. The [Rust checker](../examples/corpus.rs) compared sorted legal UCI sets and D1 counts, including repeat visits. Another test checked 9,198 positions against python-chess. The first 1,000 games from the [January 2013 Lichess standard archive](https://database.lichess.org/) supplied 61,168 accepted plies. Game 131 continued one ply after a dead position. Every legal escape forces immediate stalemate. The checker validates all alternatives and the recorded final FEN. [Regression test](../tests/adjudication.rs). Player metadata stays outside the repository.

```sh
cargo build --release --example corpus
clang++ -O3 -std=c++17 -I"$BENCH/dis/include" tools/perft/corpus.cpp -o "$BENCH/corpus"
"$BENCH/corpus" | target/release/examples/corpus
python tests/historical.py < games.pgn | target/release/examples/corpus
python3 tools/perft/report.py docs/perft-1.0.csv
```

## 0.5 historical measurements

[Raw CSV](perft-0.5.csv). The 0.5 release evaluated four cases. The current chart ranks the newer seven-case run separately.

The same four pinned native competitor executables as 0.4 ran alongside a fresh native build of tag v0.4.0, current code and a second driver calling perft_uncached. Nine shuffled rounds plus warm-up, seed 478, persistent one-worker processes, same fixtures and pipe timing as below. All 252 measured counts passed. No answers carry over between requests. No parallelism, cross-run memoization, FEN-specific logic or search. The 0.4 and 0.5 comparisons took place at different loads. Use this run's 516.0 opening baseline when comparing versions.

### Where the time went

- The previous leaf loop selected a piece dynamically and recomputed four lines with reversed arithmetic for queens. Now five specialized piece groups share one legality algorithm. [Slider indexing](../src/rules/sliders.rs) uses [magic bitboards](https://www.chessprogramming.org/Magic_Bitboards) with 107,648 entries, 841 KiB. [Deterministic generation](../tools/perft/magics.rs) produces the 128 multipliers. Const evaluation enumerates every relevant occupancy and asserts uniqueness. The runtime still rejects illegal king exposure and checks en passant on the resulting board.
- Before, even an en passant target unreachable by any pawn forced enumeration. The new path filters it first. Free pawns use parallel directional bitboards, pinned pawns get the origin-aware path. A king threat union now handles castling transit and destination together where possible.
- At depth two, the child needs only its legal reply count. Specialization removes move-list allocation, unnecessary clock counters and a recursion boundary. The full API still enumerates moves and updates counters.
- The [perft routine](../src/rules.rs) uses a 16,384-slot local table at depth five and above. Only two-ply nodes are stored. All nodes at this depth have the same turn. Full piece boards, castling and en passant must match before reuse. Any index collision becomes a miss. The cache does no work for normal API moves and is never an authorization mechanism.
- With subtree reuse, the endgame rose from 819.4 to 1,280.4 million leaves/s. In the promotion case the uncached median was higher. The matched results support a lead in this suite only. Compiler layout, OS scheduling, frequency and load can reverse narrow margins.

### Live browser and verification cost

The [30-move board sample](browser-0.5.csv) used three fresh Chrome contexts and a ten-ply opening on the production service. Median / p95 in milliseconds were 5.4 / 30.3 to the first preview frame, 140 / 151 for HTTP through JSON and 148.8 / 159.3 to the first confirmed frame. A frame callback is a proxy for presentation. These measurements do not demonstrate an improvement over the earlier 128 ms observation.

On 30 warm stateless knight submissions the deployment measured 1.916 µs median Rust move time, 36.73 µs including replay, 115.922 ms median HTTPS and 121.367 ms median WSS. A separate [local verifier test](ownership.md#threat-model-and-limits) measured a 68.6 µs median including bridge overhead. These separate samples cannot isolate individual network hops. The preview hides some wait. Moving the API closer to a measured user region and reducing synchronous service calls deserve a controlled trial before spending on another region.

## 0.4 same-machine run

[Raw observations](perft-0.4.csv) · [Current results](../README.md#how-fast-is-the-generator)

The 0.4 driver was compiled from tools/perft/senchess.rs for the native CPU and compared with the same pinned competitor executables as the prior final run. The harness shuffled process order with seed 478 and checked all 216 measured leaf counts. The previous release tables below give historical context. Clock settlement, game outcomes, claim lists and the HTTP adapter are not executed by perft. Scheduling changes between runs make within-run comparisons more useful than absolute differences across releases.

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

From the project root with the v0.1.0 and v0.5.0 tags available, set BENCH to the absolute directory containing those checkouts. The [build script](../tools/perft/build.sh) targets Apple ARM64.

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

### Owner transport check

A separate synthetic ten-ply game over one reused HTTPS connection took 131.5 ms median per move, including client signing and JSON. After revision 11 the returned finalized snapshot matched a strongly consistent read of its DynamoDB archive. The sample is too small to compare transports statistically.
