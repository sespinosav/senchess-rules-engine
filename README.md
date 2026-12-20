# Senchess Engine

[Play on engine.senchess.io](https://engine.senchess.io) · [Guía en español](docs/guia-es.md) · [API guide](docs/contract.md) · [Real payloads and responses](docs/examples.json) · [JSON Schema](docs/protocol.schema.json)

**Senchess is the standard chess rules engine.** It validates positions and submitted moves, enumerates legal continuations, adjudicates results and computes clocks. The caller chooses every move. For the standalone Rust library use `default-features = false`. Its inputs are independent of accounts, skill level, opponent software, transport and AWS.

The website is a test board. Its HTTP and WebSocket adapters can hold a session across calls. The [rules](src/rules.rs), [clock](src/clock.rs) and [stateless contract](src/protocol.rs) can all run without the session service.

**Start normally** by opening the board. Choose **New game** to change the opponent or clock. **Untimed** is the default. To set up a puzzle choose **Position / FEN → Clear**, place both kings and the other pieces, choose the side to move and set any castling rights. You can also paste a six-field FEN. Choose **Start as → Choose opponent & clock…** for a timed or multiplayer setup. Select **Load position**. A rejected setup leaves the previous game in place.

**Inspect a move** by playing e2 to e4 and opening **API**. It shows the last command and reply with private values hidden. The board previews immediately, then confirms or restores the prior position. The engine time measures Rust work on the final move. Round trip includes the network and the services.

[![How a move travels through AWS](docs/architecture.png)](docs/architecture.md)

[Architecture and state machine](docs/architecture.md) · [Full-size diagram](docs/architecture.svg) · [Implementation and deployment](docs/implementation.md) · [UI specification](DESIGN.md) · [Perft benchmarks](docs/benchmarks.md) · [Research](docs/research.md)

## Start a game with JSON

```sh
curl -sS https://engine.senchess.io/v1/play -H 'Content-Type: application/json' \
  -d '{"protocol":1,"type":"game.create","mode":"free_play"}'
```

Save the returned `game.game_id`, `actor_id` and private `token`. Send this next, substituting your own values.

```json
{"protocol":1,"type":"move.submit","game_id":"<game_id>","actor_id":"<actor_id>","token":"<token>","ply":0,"uci":"e2e4"}
```

Expect `move.accepted`, `ply: 1`, `san: "e4"`, legal replies for Black and `clock: null`. Send the same commands as JSON text over `wss://4tfufg45ud.execute-api.us-east-1.amazonaws.com/live`. Use `sync.request` to resume. Reopening the same tab uses session storage. Completed rooms are archived, including free play. Closing a tab does not immediately close a room.

### Calculate without opening a room

```json
{"protocol":1,"moves":["e2e4","e7e5"],"uci":"g1f3"}
```

`protocol` selects contract version 1. `moves` is the ordered history for a stateless request. `uci` is a single proposed move. Here the result is e4, e5, Nf3 with Black to move. A room already holds the history. [Try timed starts, invalid boards and recovery](docs/contract.md).

## Development

Run these checks on stable Rust. The oracle and browser tests use an isolated Python environment with [test dependencies](tests/requirements.txt) and Playwright Chromium. Tests that use ENGINE_URL and ENGINE_WS create synthetic games. Point them at a test deployment.

```sh
cargo fmt --check
cargo clippy --all-targets --locked -- -D warnings
cargo test --locked --release
cargo check --locked --no-default-features
cargo run --locked --release --example bench
cargo build --locked --release --example replay
python tests/differential.py
python tools/schema.py
python tests/rooms.py
python tests/editor.py
python tests/browser.py
python tests/preview.py
python tests/latency.py
python tests/network.py
```

Follow [Santiago’s Factory](AGENTS.md) and its project guide. The build uses first-party Rust tests, reference positions and browser probes. CI does not deploy. [Release steps and known limits](docs/implementation.md) cover the test service, deadline scheduling, archive recovery and coverage limits.
