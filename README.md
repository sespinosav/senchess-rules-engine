# Senchess Rules Engine

[Release 1.0.1](https://github.com/sespinosav/senchess-rules-engine/releases/tag/v1.0.1) · [MIT license](#license-and-credit) · [Play on engine.senchess.io](https://engine.senchess.io) · [Quickstart](docs/quickstart.md) · [Interactive API guide](https://engine.senchess.io/doc) · [Signed owner API](docs/ownership.md) · [Real payloads and responses](docs/examples.json) · [JSON Schema](docs/protocol.schema.json)

**Senchess Rules Engine is the standard chess rules engine.** It validates positions and submitted moves, enumerates legal continuations, adjudicates results and computes clocks. The caller chooses every move. For the standalone Rust library use `default-features = false`. Its inputs are independent of accounts, skill level, opponent software, transport and AWS.

The website is a test board. Its HTTP and WebSocket adapters can hold a session across calls. The [rules](src/rules.rs), [clock](src/clock.rs) and [stateless contract](src/protocol.rs) can all run without the session service.

[Embed in Rust](#use-the-rust-library-without-aws) · [Deploy with CloudFormation](docs/implementation.md#deploy-with-cloudformation)

**Start normally** by opening the board. Choose **Clock** beside the turn indicator to set a time control. **Sound** toggles the audio cues. **New game** opens all session settings. **Untimed** is the default. To set up a puzzle choose **Position / FEN → Clear**, place both kings and the other pieces, choose the side to move and set any castling rights. You can also paste a six-field FEN. Choose **Start as → Choose opponent & clock…** for a timed or multiplayer setup. Select **Load position**. A rejected setup leaves the previous game in place.

**Inspect a move** by playing e2 to e4 and opening **API**. It shows the last command and reply with private values hidden. The board previews immediately, then confirms or restores the prior position. The engine time measures Rust work on the final move. Round trip includes the network and the services.

[![How a move travels through AWS](docs/architecture.png)](docs/architecture.md)

[Architecture and state machine](docs/architecture.md) · [Full-size diagram](docs/architecture.svg) · [Implementation and deployment](docs/implementation.md) · [UI specification](DESIGN.md) · [Perft benchmarks](docs/benchmarks.md) · [Research](docs/research.md)

## Use the Rust library without AWS

Run `cargo new local-board` and open the new project. Replace the empty `[dependencies]` section in `Cargo.toml` with the following.

```toml
[dependencies.senchess-rules-engine]
git = "https://github.com/sespinosav/senchess-rules-engine"
tag = "v1.0.1"
default-features = false
```

Replace `src/main.rs` with this complete example. The caller chooses the move. The library leaves the original position intact, so undo can restore an earlier value.

```rust
use senchess_rules_engine::{Position, START, evaluate};

fn main() {
    let initial = Position::parse(START).expect("valid starting position");
    assert_eq!(initial.legal().len(), 20);
    assert!(initial.play("e2e5").is_none());

    let after = initial.play("e2e4").expect("legal move");
    assert!(after.black());
    assert_eq!(initial.fen(), START);
    println!("{}", after.fen());

    // Use the same stateless JSON contract locally when a result is needed.
    let (code, result) = evaluate(
        r#"{"protocol":1,"moves":["f2f3","e7e5","g2g4"],"uci":"d8h4"}"#,
    );
    assert_eq!(code, 200);
    assert_eq!(result["status"], "checkmate");
    assert_eq!(result["san"][3], "Qh4#");
    println!("checkmate · Qh4#");
}
```

Run `cargo run` from the new directory. Expect the FEN after e4 followed by checkmate on Qh4#. Substitute a six-field standard FEN for `START` to load your own position. `Position::parse` returns `None` for rejected input. Use `legal()` and `Move::uci()` to display the legal replies. Use `evaluate` with the complete move history for repetition and claims. Reserve `resume` for a checkpoint from a trusted adapter.

**What gets compiled?** [Cargo](https://doc.rust-lang.org/cargo/reference/specifying-dependencies.html#specifying-dependencies-from-git-repositories) fetches the tagged source when resolving dependencies. Commit the application's `Cargo.lock` to pin the exact revision. After the first build try `cargo run --locked --offline`. A local checkout can replace `git` and `tag` with `path = "../senchess-rules-engine"`.

| Local library | Hosted test service |
| --- | --- |
| Links the rules, clock and stateless protocol into your process | Exposes HTTP and WebSocket APIs |
| Uses `serde` and `serde_json` and their transitive dependencies | Enables the `gateway` binary with the Lambda runtime |
| Caller supplies moves and owns persistence | Adapters manage authorization, time, sessions and archives |

The local example needs no AWS credentials, remote referee or server. The default `gateway` feature belongs to the hosted build. Keep it disabled in every dependency path when embedding Rules.

## Who owns the game?

A consumer signs creation with **ML-DSA-44**. That public key owns the game. Every read, move, claim, undo and permanent close needs a new signature. The caller controls both colors and any player authorization. The Rust rules library never sees identities. [Python client](web/owner.py) · [Verification code](src/bin/referee/proof.rs) · [Threat model and wire format](docs/ownership.md)

![Signed request, verified owner and lifecycle](docs/diagrams/ownership.svg)

**Checkmate stops play. Finalize locks the record.** After Qh8#, the board reports `is_checkmate: true`, the winner is Black and the session enters REVIEW. Undo restores the prior turn and clock. Only a revision-matched `game.finalize` marks the game FINISHED and read-only. The UI asks for confirmation. New game leaves the previous game unfinalized. [Play the exact position](https://engine.senchess.io/doc#start)

## Inside one move

The diagram above shows the deployed test service. The seven detail views below follow one move from a click to a confirmed position. The Rust library can also run in a local process without AWS.

### 1. Open the board

![DNS, TLS and API Gateway routes](docs/diagrams/ingress.svg)

**Route 53** points the public hostname at **API Gateway**. **ACM** provides the certificate. The site Lambda returns the HTML, CSS, JavaScript and artwork embedded in the binary. The HTTP API sends POST /v1/play to the delivery Lambda. A separate WebSocket API holds open connections for clients that subscribe to changes. [HTTP entry point](src/main.rs) · [Domain stack](infra/domain.yaml)

### 2. Submit a move

![Preview e2e4 locally and verify the request at the service boundary](docs/diagrams/turn.svg)

The browser checks e2e4 against the last confirmed legal list and the same Rust generator in WebAssembly when available. A gray piece marks the move until the reply. The delivery Lambda checks the version, command fields and size. For a stateless request it runs the Rust evaluator locally. For a room it calls a private Lambda that verifies the credential, seat, expected ply and deadline. The Rust transport binary verifies signatures separately from the chess library. [Delivery](rooms/edge.py) · [Private coordinator](rooms/hot.py) · [Rust bridge](src/bin/referee.rs)

### 3. Calculate legality in Rust

![Three board diagrams explaining the e-file pin and the six legal destinations](docs/diagrams/pin.svg)

In this example White's rook on e2 blocks the black rook's attack on the king. Moving sideways would expose e1. Instead of trying every rook move and rebuilding the board each time, the generator restricts the destinations to the e-file. Try the diagram with `k3r3/8/8/8/8/8/4R3/4K3 w - - 0 1`.

| Technique | Why it helps |
|---|---|
| Twelve 64-bit bitboards | A bit represents one square. A single bitwise operation intersects a piece's attacks with occupancy or a set of allowed destinations. |
| Compile-time attack masks and BETWEEN | Precompute lines, pawn attacks, king steps, knight jumps and squares between aligned endpoints. Count blockers on king rays once to identify pins and check evasions. |
| [Magic bitboards](src/rules/sliders.rs) | Build rook and bishop attacks at compile time with Hyperbola Quintessence. At runtime a masked multiplication and shift index the exact attack set. Every occupancy subset is checked for collisions during compilation. |
| Specialized legality checks | King moves test the resulting occupancy. En passant can remove two blockers, so Rust checks the resulting position explicitly. Double check leaves only king moves. |
| Exact reversible history | Discard earlier positions after a pawn move, capture or loss of castling rights. Compare complete normalized boards to adjudicate repetitions. Zobrist keys identify positions for diagnostics. A matching hash alone cannot award a draw. |
| Reused move buffers | Swap two vectors during replay to avoid allocating a new reply list on every ply. For perft only, count final destinations with population counts, treating each promotion choice separately. |

The generator uses established [bitboard techniques](https://www.chessprogramming.org/Bitboards) and [Hyperbola Quintessence](https://www.chessprogramming.org/Hyperbola_Quintessence). The [research notes](docs/research.md) trace the dependencies and earlier experiments. The [rules source](src/rules.rs) and [adjudication guide](docs/adjudication.md) cover the exact position keys, intended claims and tests for dead positions.

### 4. Commit exactly one revision

![Two writers observe the same ply and only one advances the position](docs/diagrams/commit.svg)

**Signed games** use strongly consistent reads and conditional writes in [DynamoDB](rooms/sessions.py). The current owner, previous revision and open state must match. This also applies to key rotation and finalization. The session survives loss of the Valkey data, though authentication still needs the rate limiter.

For the **demo board**, ElastiCache for Valkey holds the active room in a private VPC. A Lua read returns the room and server time. Rust computes the proposed state outside Valkey. A second script compares the entire previous record and commits the board, clock, socket binding and deadline index together. A competing writer reloads the room and rechecks its guards. No move depends on reaching a particular warm Lambda. [Read](rooms/read.lua) · [Commit](rooms/store.lua) · [Private network](infra/rooms.yaml)

### 5. Settle the clock

![Five minutes minus four seconds plus two seconds gives four minutes and fifty-eight seconds](docs/diagrams/clock.svg)

**Rust** uses integer milliseconds. Valkey supplies the authoritative time. At the exact deadline the active player flags before receiving a bonus. Signed games settle on the next authenticated observation. For the demo board, **SQS** schedules short deadlines. **EventBridge** triggers a minute sweep for longer deadlines and missed notifications. Both paths recheck the latest deadline, so an old timer cannot end a later turn early. A terminal notification may arrive after the cutoff. [Clock arithmetic](src/clock.rs) · [Time-control dictionary](docs/contract.md#clock-dictionary)

### 6. Confirm, recover and archive

![Reply to the caller, broadcast the public snapshot and reconnect](docs/diagrams/notify.svg)

The delivery Lambda returns SAN, FEN, legal replies and the current clock. API Gateway sends peer updates over the socket. The client colors a checked king's square red, plays a short sound if enabled, and restores the previous board on rejection. A disconnected client sends sync.request before continuing.

![DynamoDB transactions, stream export and partitioned analytics](docs/diagrams/archive.svg)

After the test board explicitly finalizes a session, **DynamoDB** stores the result and participant history conditionally. A stream invokes the export Lambda. It writes a Parquet object to **S3** under the game's end date and mode. **Glue** defines the projected partitions for **Athena**. The library does no database work. [Export code](rooms/lake.py) · [Glue catalog](infra/runtime.yaml) · [Recovery and limits](docs/implementation.md)

## AWS deployment

CloudFormation manages four stacks in `us-east-1`. The [rooms stack](infra/rooms.yaml) owns the network, Valkey, history, queues and private bucket. The [sessions stack](infra/sessions.yaml) adds durable sessions and private DynamoDB access. The [runtime stack](infra/runtime.yaml) owns the six Lambda functions, IAM roles, logs, API Gateway routes, event sources, schedule and Glue catalog. The [domain stack](infra/domain.yaml) connects the HTTP API to `engine.senchess.io` over TLS.

A release builds ZIPs locally, stages them by SHA-256 in the private bucket and submits a CloudFormation change set. The board gets its WebSocket host from the runtime stack. The signing seed remains in Parameter Store. [Build, review, deploy and roll back](docs/implementation.md#deploy-with-cloudformation).

## How fast is the generator?

**Senchess ranked first against four other engines in all seven perft tests on the same Apple A18 Pro.** Each engine used one worker. The fastest rival was GigaChess. The lead ranged from 9.8% on tactics to 80.0% on the deeper opening tree.

[![Ranked geometric mean in millions of legal leaves per second. Senchess 1,355.4, GigaChess 1,020.1, Disservin 348.4, Stockfish 257.1 and Ethereal 35.8.](docs/diagrams/leaderboard.svg)](docs/benchmarks.md)

**How to read the charts.** D5 means five half-moves ahead. Each bar counts millions of legal move sequences reaching that depth per second. Higher is faster. Gold marks Senchess. Each panel scales to the fastest engine in that position. This test measures legal tree traversal, independent of playing strength or web latency.

[![Ranked medians for each test, highlighting Senchess and the margin over the fastest rival.](docs/diagrams/fixtures.svg)](docs/benchmarks.md#seven-positions)

For trees at depth five or deeper, the generator packs twelve piece bitboards into four exact bit planes. A fifth word includes castling rights and relevant en passant targets. A 32,768-slot table stores the two-ply count only for the current call. A hit requires full key equality. This reduced repeated work on the opening tree. **Opening D5 improved from 923.9 to 1,207.9 million leaves/s** against the previous release in the same run. The API does not invoke perft.

[All 441 timings](docs/perft-1.0.csv) · [Versions and cache comparison](docs/benchmarks.md#seven-positions) · [Method and upstream revisions](docs/benchmarks.md#reproduce)

### How much time does one move take?

[![Local move latency at 1,000, 10,000 and 100,000 resident games, with median, p95 and p99.](docs/diagrams/capacity.svg)](docs/benchmarks.md#local-capacity)

The four-worker local test measured **384,824 moves/s** at 100,000 resident games. Its median was 8.38 µs per checkpoint update. The browser also waits for the display, network, authentication and storage. [Production timings and limitations](docs/benchmarks.md#production-latency) · [Interactive API](https://engine.senchess.io/doc) · [Browser checks](docs/engineering/audit-ux-2026-12-20.md)

## Start a signed game

Install `pqcrypto==0.4.0` and `requests`. Run the following from the repository root. Keep the same key pair in secure storage in production. This short example uses a disposable pair.

```python
from web.owner import ml_dsa_44, send

keys = ml_dsa_44.generate_keypair()
game = send({"type":"game.create"}, keys)
game = send({"type":"move.submit", "game_id":game["game_id"],
             "revision":game["revision"], "uci":"e2e4"}, keys)
print(game["board"]["moves_san"])
```

## Try the website guest adapter with JSON

```sh
curl -sS https://engine.senchess.io/v1/play -H 'Content-Type: application/json' \
  -d '{"protocol":1,"type":"game.create","mode":"free_play"}'
```

Save the returned `game.game_id`, `actor_id` and private `token`. Send this next, substituting your own values.

```json
{"protocol":1,"type":"move.submit","game_id":"<game_id>","actor_id":"<actor_id>","token":"<token>","ply":0,"uci":"e2e4"}
```

Expect `move.accepted`, `ply: 1`, `san: "e4"`, legal replies for Black and `clock: null`. Send the same commands as JSON text over `wss://4tfufg45ud.execute-api.us-east-1.amazonaws.com/live`. Use `sync.request` to resume. Reopening the same tab uses session storage. Only explicit finalization archives a session. Closing a tab does not immediately close a room.

### Calculate without opening a room

```json
{"protocol":1,"moves":["e2e4","e7e5"],"uci":"g1f3"}
```

`protocol` selects contract version 1. `moves` is the ordered history for a stateless request. `uci` is a single proposed move. Here the result is e4, e5, Nf3 with Black to move. A room already holds the history. [Try timed starts, invalid boards and recovery](docs/contract.md).

## Rules coverage

See the [FIDE coverage matrix and limits](docs/adjudication.md). The service supports draw claims before an intended move and proven dead positions, including sealed pawn regions. The synchronous path has a bounded proof budget. A complex position can remain unresolved. The project makes no blanket certification claim.

## Development

Run these checks on stable Rust. The oracle and browser tests use an isolated Python environment with [test dependencies](tests/requirements.txt) and Playwright Chromium. Tests that use ENGINE_URL and ENGINE_WS create synthetic games. Point them at a test deployment.

```sh
rustup target add wasm32-unknown-unknown
sh infra/wasm.sh
node tests/wasm.js
cargo fmt --check
cargo clippy --all-targets --locked -- -D warnings
cargo test --locked --release
cargo check --locked --no-default-features
cargo run --locked --release --example bench
cargo build --locked --release --example replay
python tests/differential.py
python tools/schema.py
cargo build --release --locked --bin referee
python tests/guard.py
python tests/ownership.py
python tests/release.py
python tests/web_release.py
python tests/review.py
python tests/invitations.py
python tests/rooms.py
python tests/claims.py
python tests/feedback.py
python tests/editor.py
python tests/browser.py
python tests/preview.py
python tests/latency.py
python tests/network.py
```

Follow [Santiago’s Factory](AGENTS.md) and its project guide. The build uses first-party Rust tests, reference positions and browser probes. CI does not deploy. [Release steps and known limits](docs/implementation.md) cover the test service, deadline scheduling, archive recovery and coverage limits.

## License and credit

You can use, modify and redistribute Senchess Rules Engine, including commercially, under the [MIT License](LICENSE). Keep the complete copyright and permission notice in copies or substantial portions. The copyright notice includes the original source URL.

> Copyright (c) 2026 Santiago Espinosa Valderrama, Senchess Rules Engine (https://github.com/sespinosav/senchess-rules-engine)

For a credits page, link to [Senchess Rules Engine by Santiago Espinosa Valderrama](https://github.com/sespinosav/senchess-rules-engine). Retain the full license text with the distribution.

The [GitHub mark](web/octicons-LICENSE.txt) comes from [Octicons](https://github.com/primer/octicons). The bundled [Cinzel](web/cinzel-OFL.txt), [DM Sans](web/dm-sans-OFL.txt) and [Spectral](web/spectral-OFL.txt) fonts and third-party tools under `.factory/` retain their own licenses.
