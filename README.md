# Senchess Engine

[Play online](https://engine.senchess.io) · [AWS endpoint](https://9uwowniga4.execute-api.us-east-1.amazonaws.com/) · [Protocol](docs/contract.md) · [Research and measurements](docs/research.md) · [Design](DESIGN.md)

A Rust standard-chess rules engine and a free board for playing both sides. Select a piece, select a destination, then inspect the legal reply count, engine time and end-to-end delay. Load a six-field FEN to start elsewhere. The browser keeps the current branch in memory. Reloading clears it.

## Architecture

[![How a move travels from the browser to AWS and back](docs/architecture.png)](docs/architecture.md)

[Architecture guide](docs/architecture.md) · [Full-size SVG](docs/architecture.svg) · [Same-machine engine benchmarks](docs/benchmarks.md)

The board previews a move from the last confirmed legal list while Rust validates it on AWS. It restores the prior position if the request fails. The browser displays server time and round trip separately.

## Try the service

```sh
curl -sS https://engine.senchess.io/v1/play -H 'Content-Type: application/json' \
  -d '{"protocol":1,"moves":["e2e4","e7e5"],"uci":"g1f3"}'
```

Send the same JSON as a text frame to `wss://4tfufg45ud.execute-api.us-east-1.amazonaws.com/live`. Expect SAN e4, e5, Nf3 and black to move. No token required. One outstanding request per connection. No storage or analysis.

## Local checks

Use Rust stable (tested 1.100.1). The library can be consumed with default features disabled. The gateway binary uses the Lambda runtime. For an offline request use the replay example.

```sh
cargo fmt --check
cargo clippy --all-targets --locked -- -D warnings
cargo test --locked --release
cargo test --locked --no-default-features
cargo run --locked --release --example bench
echo '{"protocol":1,"uci":"e2e4"}' | cargo run --locked --release --example replay
```

For optional QA in an isolated Python environment install the packages listed in tests/requirements.txt. Install Chromium with `python -m playwright install chromium --only-shell`. The oracle is test-only and never shipped with the service.

```sh
export ENGINE_URL=https://engine.senchess.io
export ENGINE_WS=wss://4tfufg45ud.execute-api.us-east-1.amazonaws.com/live
python tests/differential.py
python tests/network.py
python tests/browser.py
python tests/latency.py
python tests/preview.py
```

## Deployment

Build with `rustup target add aarch64-unknown-linux-musl` and `sh infra/build.sh`. With boto3, an authorized AWS profile and DEPLOY_ACCOUNT set to the intended account number, run `python infra/deploy.py` from the root. It creates or updates Senchess resources in us-east-1, publishes a Lambda version and prints API identifiers. Environments must be isolated by account. The live integrations use the unqualified function. Redeploy a known-good tagged build to roll back. Confirm /health and both protocol probes. No credentials or automatic deploys in CI.

The independent CloudFormation stack `senchess-engine-domain` uses infra/domain.yaml with Api set to the printed HTTP API ID and Zone set to the public senchess.io hosted zone ID without a prefix. Keep the ACM validation record for renewals. Registration is separate. Do not re-register on deploy.

## Scope

Standard chess, FEN validation of structural conditions, UCI input, SAN output, checkmate, stalemate, common insufficient material and automatic 75-move and fivefold draws. Threefold and fifty-move flags reflect the current position. Full historical reachability, arbitrary dead positions, prospective claims, clocks, PGN, stored games, opponents, search and rankings remain outside this release. This public endpoint cannot authorize a competitive result.

## Engineering practice

Santiago’s Factory 0.3.0 at 830889678e70abca29f934b80782e7df8f0f9288 is vendored. Follow AGENTS.md. Run the local doctor with Python 3.12 after restoring Factory dependencies in fresh clones. Factory procedures plus Clippy, perft, the isolated oracle and browser probes covered this stack. No extra third-party skills were installed. The initial empty project had no graph. A subsequent Position impact traversal found 39 nodes. Treat UI and wire compatibility as explicit test boundaries.
