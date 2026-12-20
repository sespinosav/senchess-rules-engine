# Senchess Rules Engine · implementation and release plan

[Rules API](contract.md) · [State machine](architecture.md) · [UI specification](../DESIGN.md) · [Board walkthrough](quickstart.md)

## Contract first

The caller supplies a starting position, an ordered prefix and at most one proposed move. The result describes the board and every legal continuation. Omitting the move leaves the requested position unchanged. Repeating a calculation has no side effects. Neither the order of legal moves nor the time spent computing them conveys playing strength.

| Layer | Inputs | Responsibility | Acceptance check |
|---|---|---|---|
| Rust Position | FEN or START, optional UCI | Bitboard attacks, legal generator, make move, SAN, checks, material, counters, exact repetition keys | Published perft counts, pinned en passant, castling, promotions, oracle comparison |
| Rust protocol | Version, FEN, moves, uci | Bounded replay, current status and claims, checked square, legal mask and timings | Deterministic position hash and no implicit move. Identity fields rejected by the pure contract. |
| Rust clock | Control, active color, balances, now, commit flag and side move count | Compute deadline, settlement and stage transition with integer arithmetic | Asymmetry, exact deadlines, aborted turns, refunds and overtime |
| Optional session adapter | Commands, private seat token, expected ply, server time | Authorize the seat, invoke Rust, commit one revision and notify subscribers | Only one concurrent submission succeeds. Sync cannot create a move. |
| Test board | Last confirmed state and local selection | Preview, inspect JSON, show legal destinations, edit FEN, render timers | Keyboard and narrow-screen tests, rejected setup recovery, masked credentials |

The standalone build uses `cargo check --locked --no-default-features`. Application adapters live outside the library. The Rust stdin bridge only handles rule calculations, clock inputs and per-color material checks. Public clients never supply the authoritative timestamp or a clock balance to the session endpoint. Every move must be proposed by an external caller. External actor labels are session metadata.

The [signed owner service](ownership.md) uses the local release binary to derive the demo public fingerprint at deploy time. The deployment creates a SecureString only if absent. Pin that fingerprint in the private function environment. Preserve this parameter across redeployments. The delivery role alone among the runtime roles can read this parameter. Never commit it or print a decrypted response. Update the scheduler, sweep and delivery packages whenever their shared adapter changes. For rollback preserve final records and protocol guards. Do not revert a live coordinator to a version that treats REVIEW as an active position.

## Verification sequence

1. Run the Rust checks in the [README](../README.md). Compare all legal replies against the reference implementation after building examples/replay. Regenerate docs/protocol.schema.json and validate the [redacted traces](examples.json). Keep the protocol number stable for compatible additions.
2. Use an isolated API deployment. Test the initial position, Black to move, unsupported starts, invalid rights, check and rollback. Verify an out-of-turn command cannot advance the position. Verify both transports and a duplicated expected ply. Check flag fall with no client request.
3. Inspect the actual board at desktop and narrow widths. Create a position graphically and from the equivalent FEN. Test every clock family in Rust and an asymmetric game through the API. Recheck promotion, en passant, castling, disconnect and refresh.
4. Inspect logs for errors, the pending archive queue and the terminal record. A restart must not create a second move. Replay a failed archive using its original game key. Never log tokens or invitations.

## Deploy the test service

Use a separate AWS account for each environment. Set DEPLOY_ACCOUNT to the expected account ID. The Lambda packaging scripts require boto3 and Python 3.12. Keep BUILD outside the checkout. For the original HTTP and WebSocket API bootstrap use infra/deploy.py after running the following.

```sh
rustup target add wasm32-unknown-unknown aarch64-unknown-linux-musl
cargo build --locked --release --bin referee
sh infra/build.sh
```

On a new deployment provision infra/rooms.yaml as senchess-rooms in us-east-1. Run `python infra/sessions.py` once after the rooms stack is ready to add the signed session table and its private gateway endpoint. Set HTTP_API and WS_API to the bootstrap IDs. Update the test board socket host and its connect-src allowlist for this environment. The optional domain templates infra/domain.yaml and infra/apex.yaml take the HTTP Api and Route 53 Zone. Domain registration is separate. Preserve ACM validation records.

Build the two Python dependencies in a fresh BUILD directory. Only the analytics adapter needs PyArrow.

```sh
python -m pip install --target "$BUILD/redislib" --no-deps redis==5.2.1
python -m pip install --target "$BUILD/arrow" --no-deps --only-binary=:all: \
  --platform manylinux2014_aarch64 --implementation cp --python-version 3.12 \
  numpy==2.2.6 pyarrow==18.1.0
(cd "$BUILD/arrow" && zip -qr "$BUILD/arrow.zip" numpy numpy.libs pyarrow -x '*tests/*' '*__pycache__*')
python infra/services.py hot edge timers sweep lake wire routes
python infra/catalog.py
```

The timer function retains its original AWS name senchess-cpu. Its package contains only the transport code and referee bridge. The queue accepts timeout notifications. The minute sweep handles missed deadlines and pending archives. For later updates deploy just the named components that changed. Verify HTTP, WebSocket default route responses and GET /health before serving traffic. Services use unqualified function names. Rebuild and redeploy the last compatible commit to roll back. Preserve the live Valkey schema and terminal records during rollback.

## Measured limits and next rules checks

- The [perft comparison](benchmarks.md) measures move generation on one machine. It does not measure network time. In a separate 30-move 0.3 Chromium sample the median first visible frame was 8 ms, HTTP round trip 124 ms, confirmed frame 139 ms. The respective p95 values were 35, 148 and 160 ms. These are samples from one client. Preview can hide transport delay but cannot eliminate it.
- Entry checks reject structurally invalid or terminal starts. See the [FIDE coverage matrix](adjudication.md) for bounded dead-position analysis, intended claims and limitations of a supplied FEN.
- Protocol 1 allows 8 KiB and signed protocol 2 allows 12 KiB. Session writes update a checkpoint and carry a single UCI move. Undo reconstructs its checkpoint on demand. Signed sessions use DynamoDB with conditional writes and point-in-time recovery. See [capacity and deployment checks](release-1.0.md).
- The demo session layer uses a single primary shard, asynchronous replication and no eviction. A failover can lose a recent write. Active games are not durable event logs. The minute sweep scans at most 32 due games and 32 pending archives per run. Late notifications do not extend a clock. Monitor memory, queue age, archive lag and error rates before increasing traffic. Closed games remain in hot storage for 24 hours after acknowledgement. Unclosed untimed sessions expire after 24 hours of inactivity.
- At the observed regional node price of USD 0.0128 per hour per node, two nodes over 730 hours are about USD 18.69. Requests, compute, data, DNS and storage are additional. The USD 50 monthly target is not a hard cap. Check actual charges before expanding capacity.
- This is a practice deployment. Refresh in the same tab uses session credentials. There is no public account recovery or ranking system. Physical devices, assistive technology, sustained load and regional disaster recovery remain unverified.
