# Senchess Rules Engine 1.0.0

20 December 2026 · [Board](https://engine.senchess.io/) · [API guide](https://engine.senchess.io/doc) · [Signed commands](ownership.md) · [Benchmarks](benchmarks.md)

## Contract

The stable surface covers standard digital chess. Consumers supply every move, govern player permissions, choose the initial position and clocks and decide when to finalize. Checkmate, resignation, a draw, cancellation or timeout stops play for review. A locked record can only be read. Use revision for concurrency and Unix milliseconds for timestamps. Clock settlement can advance a revision on a read.

Use the package `senchess-rules-engine`, the Rust module `senchess_rules_engine` and the [1.0 signing domain](ownership.md#wire-format). Regenerate signatures with the current client. Only the current domains are verified. No compatibility alias or old session migration is provided. The API path stays /v1/play. The JSON protocol number selects the calculator or demo (1) and the signed owner API (2). It is independent of the software release.

Within 1.x keep existing command names, required inputs, field semantics and finalization behavior stable. Treat response fields as extensible. Clients should tolerate additional optional fields and handle unfamiliar errors without retrying a mutation blindly. Use the [schema](protocol.schema.json) to test a pinned release.

## Verification record

| Check | Evidence |
|---|---|
| Core | 35 Rust integration tests, formatting, Clippy with warnings denied, library without gateway features, native and Linux ARM64 builds. Local dependency audit used 1,663 advisory records. |
| Legal move generation | All 441 perft measurements matched their reference counts. [Ranked fixtures and controls](benchmarks.md#seven-positions). |
| Replay | Two million generated position samples, 9,198 python-chess comparisons, 1,000 historical games and a 600-ply regression. One historical game continued one ply beyond a proven dead position. |
| Owner isolation | [Offline handler tests](../tests/guard.py) checked wrong keys, altered signatures, replay, schema, conflicting writes, rotation, recovery after clearing the simulated cache and rate limits. |
| AWS | [Live checks](../tests/release.py) exercised fresh signed games. Simultaneous undo, move and finalize produced one commit and two conflicts. Timed checkmate was undone and finalized. HTTP and WSS returned the same locked state. |
| Durability | In a [ten-ply signed sample](signed-1.0.csv) the strongly consistent DynamoDB record matched the API after creation, every move and finalization. Expiry was absent on the final record. The median signed round trip was 142.58 ms. |
| Browser | [Review](engineering/audit-ux-2026-12-20.md) covers API navigation, clocks, starting colors, en passant, castling, underpromotion, illegal moves, pending feedback, checkmate, undo and finalization. |
| Scale | [Local capacity](benchmarks.md#local-capacity) exercises 1,000, 10,000 and 100,000 resident games with four workers. This measures the local Rust update path. |
| AWS release | us-east-1, site Lambda version 14. The served HTML, CSS, scripts, Python example, schema and WASM matched the build. The private session stack was active with point-in-time recovery enabled. |

## Cost model

This illustrative estimate uses us-east-1 public prices before free allowances. For one million **short signed HTTP moves**, the model totals about **USD 2.96 in variable request and compute charges**.

| Component | Assumption | USD |
|---|---|---:|
| [HTTP API](https://aws.amazon.com/api-gateway/pricing/) | One million requests in the first tier | 1.00 |
| [Lambda requests](https://aws.amazon.com/lambda/pricing/) | Two invocations per command | 0.40 |
| Lambda duration | Two 512 MiB ARM64 functions, combined mean of 46.89 ms, about 23,445 GB-seconds | 0.31 |
| [DynamoDB](https://aws.amazon.com/dynamodb/pricing/on-demand/) | One strong read unit and an estimated 1.8 standard write units per move | 1.25 |

The ten-minute CloudWatch window mixed operations including the demo, with 400 delivery and 341 private invocations. The duration estimate uses their separate means of 34.87 ms and 12.02 ms. The [short game](signed-1.0.csv) used provision-free, on-demand writes. Write units are estimated by rounding the larger compressed record size up to 1 KiB including an allowance for attributes. A longer game costs more. A transaction spanning multiple items costs extra. Allow separately for storage, point-in-time recovery, traffic, logs, WebSocket time, demo archives, timers, DNS and taxes. Two existing Valkey nodes at the earlier observed rate of USD 0.0128 per node-hour contribute about USD 18.69 per 730-hour month. USD 50 per month is a planning target. This estimate is not an invoice or an enforced spending cap.

## Release limits

- The [FIDE coverage matrix](adjudication.md) distinguishes proven dead positions from unresolved ones. The online proof budget is finite. Full retrograde legality of arbitrary FENs, physical play and arbiter procedures are outside the guarantee.
- The deployed service missed three performance targets in this sample. Warm submitted moves were 1.268 µs against a goal below 1 µs. Browser preview was 11.05 ms against 5 ms and board HTTP was 142 ms against 80 ms. The D5 throughput target of 1,200 million leaves/s was met.
- The signed snapshot persists independently of Valkey. The demo remains cache-backed. No production failover was induced. Multi-region recovery, sustained AWS load, physical devices, screen readers and formal security certification were not tested. The 25 requests/s gateway targets remain in force.
- For recovery, preserve the signed sessions table and SSM key. Deploy only mutually compatible signer and verifier packages. If a write result is uncertain, fetch the current revision before retry. Never restore an older live table over an existing finalized record. Restore point-in-time backups to an isolated table and reconcile revisions first.
