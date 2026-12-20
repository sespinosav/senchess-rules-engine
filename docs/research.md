# Sanchess Rules Engine · design and performance investigation

> Historical experiments from the first release. For the current generator, see the [0.4 measurements](benchmarks.md) and [rules coverage](adjudication.md).

## What this release measures

Players need a fast, correct answer to “may I move here?” and “what is legal next?”. Playing strength requires a different experiment. Counting legal leaves does not measure playing strength, server capacity, or network delay. This release has no AI opponent.

## Evidence and limits

| Source examined | Decision for Sanchess Rules Engine |
|---|---|
| [Lila](https://github.com/lichess-org/lila/tree/f821455) and [GameProxy](https://github.com/lichess-org/lila/blob/f821455/modules/round/src/main/GameProxy.scala) | A live match has an owner. The proxy keeps state and stages writes. Our free board can replay client-owned state. A future competitive path must persist accepted moves before acknowledging them. |
| [lila-ws](https://github.com/lichess-org/lila-ws/tree/3dd14ad) | Dedicated socket traffic and Redis make sense for fan-out. For one person playing both sides, a managed socket with direct request/reply avoids a broker. |
| [scalachess Position](https://github.com/lichess-org/scalachess/blob/26ced6f/core/src/main/scala/Position.scala) and [History](https://github.com/lichess-org/scalachess/blob/26ced6f/core/src/main/scala/History.scala) | Separate legal state and repetition history. Normalize an en passant target only for repetition and only when a capture is legal. |
| [Chess.com connection architecture](https://support.chess.com/en/articles/9010617-why-can-t-i-connect-to-chess-com-when-other-sites-are-working-fine) | Realtime routing and shared pools matter for geography. Measure from several player regions before replicating. No access to private implementation or internal benchmarks. |
| [Cargo targets](https://doc.rust-lang.org/cargo/reference/cargo-targets.html), [Axum](https://github.com/tokio-rs/axum) and [AWS Rust runtime](https://github.com/awslabs/aws-lambda-rust-runtime) | A library, a transport binary, examples and integration tests share one lockfile. The optional gateway isolates AWS dependencies. A separate server framework buys little for one operation. |
| [FIDE laws, articles 3, 5, 9](https://handbook.fide.com/chapter/e012023) and [perft fixtures](https://www.chessprogramming.org/Perft_Results) | Test move legality separately from adjudication. Perft deliberately ignores automatic draw rules. Checkmate takes priority at ply 150 without a pawn move or capture. |

Three Lichess repositories were fetched locally and relevant code paths inspected. This is a focused source review. No Lichess implementation or external engine is linked into the product. The test oracle is a separate Python process.

## Mathematics and implementation

Number a1 as bit zero and h8 as bit 63. Twelve u64 piece sets and a 4 KiB compile-time table cover lines, leapers and pawn attacks. A sliding line uses [Hyperbola Quintessence](https://chessprogramming.org/Hyperbola_Quintessence). For occupancy O masked to one line excluding the origin bit b, and bit reversal R, compute

    attacks = mask AND ((O − b) XOR R(R(O) − R(b)))

Subtraction wraps modulo 2^64. Borrow runs through empty bits until the nearest blocker. The reversed subtraction covers the opposite direction. The mask removes spill between squares. Remove friendly destinations at the end. This avoids CPU-specific PEXT dispatch and magic lookup tables. Benchmark those alternatives on the actual Lambda CPU before assuming either wins.

**King safety shortcut.** If the king is safe, the mover is a non-king, and the origin is off every ray through the king, removing it cannot expose a slider. Occupying the destination can only block or remove an attacker. Enemy leapers do not acquire new attack squares by a change of occupancy. En passant removes another square and always takes the full check. In-check positions and king moves also take the full check. Castling tests the origin, transit and resulting board. This is a conservative application of known geometry. No novelty or speed record is claimed.

**State.** Copy a compact position per child and restore by keeping the parent. This simplifies undo and avoids shared mutation. Perft emits children directly with no heap list per node. The protocol keeps a legal list for SAN disambiguation, compares UCI bytes without formatting every candidate and uses exact repetition keys including side, rights and effective en passant. With h history plies, this consumes O(h) storage and up to O(h²) equality comparisons, bounded at 512 plies. A later match owner can maintain incremental counts and checkpoint on irreversible moves.

## Reproduction and results

Run `cargo run --release --example bench`. On one Apple A18 Pro host, Rust 1.100.1, one worker, thin LTO, compare the original full safety check to the ray shortcut. Each row summarizes three alternating runs per build with one warm-up and eleven timed trees each. Numbers are millions of leaf positions per second. Both binaries assert the same counts.

| Tree | Full check, three medians | Ray shortcut, three medians | Median of medians |
|---|---|---|---|
| Initial depth 5, 4,865,609 | 29.97 / 39.14 / 40.79 | 44.56 / 45.05 / 45.30 | +15.1% |
| Kiwipete depth 4, 4,085,603 | 40.17 / 42.40 / 41.09 | 43.31 / 46.67 / 45.14 | +9.9% |

The baseline is reproducible by replacing the verify guard in Position::generate with an unconditional child check. Runs shared a host with other work and order was fixed. The size of the gain is uncertain. The same direction in every pair and unchanged results on 9,198 generated positions supported keeping the shortcut.

### Network experiment

Run `tests/network.py` from the same client location. US East (N. Virginia), ARM64 Lambda, 512 MB. Reused transports, e4 e5 Nf3, first request excluded, then 30 sequential samples per transport. The first HTTPS call took 359 ms and the first message on an already connected socket took 110 ms. Neither establishes a Lambda cold start. Values below show median / nearest-rank p95.

| Transport | Final move µs | Rules including setup and replay µs | Client round trip ms |
|---|---|---|---|
| HTTPS | 2.00 / 2.31 | 30.51 / 39.07 | 103.31 / 118.91 |
| WebSocket | 2.00 / 2.22 | 40.38 / 59.18 | 109.17 / 123.33 |

The final move includes finding it in the precomputed legal set, applying it, generating replies, updating draw status and SAN. It excludes parsing, earlier moves, output encoding and the network. The board uses HTTPS. Show already supplied destinations immediately. For lower perceived latency, compare a WASM preview against regional routing and keep server validation. Before capacity claims, test cold starts, long replays, varied positions, concurrent clients, reconnects, throttling and cost under a controlled load on isolated infrastructure.

## Scale and cost

The two [API Gateway](https://aws.amazon.com/api-gateway/pricing/) stages throttle at 25 requests/s each with a 60 burst. [Lambda](https://aws.amazon.com/lambda/pricing/) runs only on request. [Route 53](https://aws.amazon.com/route53/pricing/) holds one zone. No NAT, EC2, Redis, relational database or paid inference runs idle. Static files share the Lambda release and binary assets cache in the browser. Move them to a CDN when transfer or cold page loads dominate.

Illustrative us-east-1 monthly scenario without free allowances, taxes or registration. One million HTTP calls at $1 per million, one million Lambda invocations at $0.20 per million plus 0.5 GB × 10 ms × one million × $0.0000133334/GB-s ≈ $0.067. Allow $0.50 for the zone. Subtotal ≈ $1.77 before DNS queries, responses, logging, monitoring and assets. With 5 GB at an illustrative $0.09/GB and 1 GB of logs at $0.50/GB this approaches $2.72. One million additional socket exchanges of two small messages and one million connected minutes add roughly $2.25 in gateway fees plus Lambda, logging and transfer. These are assumptions, not observed billing. Throttles are best-effort and the $50 target is not a spending cap.

Watch API Gateway Count, 4xx/5xx and Latency, Lambda Errors, Duration, Throttles, ConcurrentExecutions and billed usage. Investigate sustained usage above 10 requests/s or cost projections near $40. Raise quotas after load testing. Move long-lived matches to single-writer partitions with version checks, authenticated seats, idempotent receipts and durable checkpoints. Keep private search separate with deadlines, cancellation and budgets. Compare paired openings, swapped colors, equal hardware, bounded memory and held-out positions before claiming any playing-strength advantage.
