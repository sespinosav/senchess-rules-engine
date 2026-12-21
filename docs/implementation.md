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

The [signed owner service](ownership.md) pins the demo signer’s public fingerprint in the private function environment. The signing seed is an existing SecureString. Deploying code leaves it untouched. Preserve this parameter across redeployments. The delivery role alone among the runtime roles can read this parameter. Never commit it or print a decrypted response. Update the scheduler, sweep and delivery packages whenever their shared adapter changes. For rollback preserve final records and protocol guards. Do not revert a live coordinator to a version that treats REVIEW as an active position.

## Verification sequence

1. Run the Rust checks in the [README](../README.md). Compare all legal replies against the reference implementation after building examples/replay. Regenerate docs/protocol.schema.json and validate the [redacted traces](examples.json). Keep the protocol number stable for compatible additions.
2. Use an isolated API deployment. Test the initial position, Black to move, unsupported starts, invalid rights, check and rollback. Verify an out-of-turn command cannot advance the position. Verify both transports and a duplicated expected ply. Check flag fall with no client request.
3. Inspect the actual board at desktop and narrow widths. Create a position graphically and from the equivalent FEN. Test every clock family in Rust and an asymmetric game through the API. Recheck promotion, en passant, castling, disconnect and refresh.
4. Inspect logs for errors, the pending archive queue and the terminal record. A restart must not create a second move. Replay a failed archive using its original game key. Never log tokens or invitations.

## Deploy with CloudFormation

Only the hosted service needs these steps. [Embed the Rust library](../README.md#use-the-rust-library-without-aws) to run without AWS.

All service resources are declared in four CloudFormation stacks in `us-east-1`. Deploy in this order. Wait for each stack to finish before planning its dependents.

| Step | Stack | Resources and handoff |
| --- | --- | --- |
| [rooms](../infra/rooms.yaml) | `senchess-rooms` | VPC, private subnets, Valkey, DynamoDB history, SQS and private S3 bucket. Exposes the stream, queue URL, network and bucket to the runtime |
| [sessions](../infra/sessions.yaml) | `senchess-sessions` | Durable sessions and private DynamoDB endpoint. Uses the rooms VPC and its main route table |
| [runtime](../infra/runtime.yaml) | `senchess-rules-runtime` | Six Lambda functions, roles, log groups, invocation grants, HTTP and WebSocket APIs, routes, integrations, stages, event sources, EventBridge schedule and Glue database and table |
| [domain](../infra/domain.yaml) | `senchess-engine-domain` | ACM certificate, API mapping and Route 53 alias for `engine.senchess.io`. Uses the HTTP API output |

The root domain and its landing page are managed separately. The runtime uses unqualified function ARNs. Its WebSocket ID supplies the browser endpoint, documentation, content security policy, connection permissions and callback URL.

### Build artifacts

Use Python 3.12 in a virtual environment, stable Rust and the `zip` utility. Set `BUILD` to a clean directory outside the repository and `DEPLOY_ACCOUNT` to the independently verified 12-digit account ID. Use a dedicated AWS account per environment. The two existing subnet availability zones are pinned to preserve physical resources. Confirm their availability before creating a new installation.

```sh
python -m pip install boto3==1.42.97
rustup target add wasm32-unknown-unknown aarch64-unknown-linux-musl
sh infra/build.sh
python infra/package.py "$BUILD" web
```

The web ZIP contains the ARM64 bootstrap with the board and WebAssembly preview. A full initial release also needs the following bundles.

```sh
python -m pip install --target "$BUILD/redislib" --no-deps redis==5.2.1
python -m pip install --target "$BUILD/arrow" --no-deps --only-binary=:all: \
  --platform manylinux2014_aarch64 --implementation cp --python-version 3.12 \
  numpy==2.2.6 pyarrow==18.1.0
(cd "$BUILD/arrow" && zip -qr "$BUILD/arrow.zip" numpy numpy.libs pyarrow -x '*tests/*' '*__pycache__*')
python infra/package.py "$BUILD" referee delivery analytics
```

The private referee bundle includes the Rust bridge, Lua and Redis client. Delivery, timer (`senchess-cpu`) and sweep share one ZIP and three handlers. Package both `delivery` and `referee` when changing the bridge. Analytics alone carries PyArrow.

### Review and apply

The [release helper](../infra/deploy.py) checks the account, reads upstream outputs and stages ZIPs under `build/rules/<sha256>.zip` in the private bucket. It verifies the stored digest and submits a CloudFormation change set. All provisioning and Lambda updates run through CloudFormation. Only the named package hashes change during a code release. Review the stack, change set and parameter changes in AWS before executing the printed command.

For a routine web release, use the two commands below. Replace `NAME` with the exact name printed by the plan. The helper refuses removals, replacements and incomplete reviews. An identical plan reports `No changes`.

```sh
python infra/deploy.py plan runtime --packages web
python infra/deploy.py apply runtime --change-set NAME
```

For a fresh installation, run `plan rooms`, `plan sessions`, `plan runtime --packages web delivery referee analytics` and `plan domain` with the same helper. Apply each change set before continuing. For a template-only change omit `--packages`. The HTTP API can also be used without a custom domain. The domain stack requires the existing public hosted zone ID in `HOSTED_ZONE_ID` at creation. Domain registration is outside the stack.

**Key custody.** Provision the demo signer under `/senchess/board/ml-dsa-44` as a SecureString before the first runtime creation. The existing service already has this key. Its value is a base64-encoded 32-byte ML-DSA-44 seed. Supply only `BOARD_OWNER_FINGERPRINT`, the lowercase hexadecimal SHA-256 of the raw public key, when creating the runtime. The deployment helper never fetches, prints or rotates the seed. CloudFormation preserves the previous fingerprint on updates. [AWS::SSM::Parameter](https://docs.aws.amazon.com/AWSCloudFormation/latest/TemplateReference/aws-resource-ssm-parameter.html) does not create SecureString parameters.

### Verification and recovery

Production adopted the existing named resources through an import-only change set. Keep their logical IDs stable. Both WebSocket integrations are retained for parity with the imported API. The three active routes point at `SocketDeliveryIntegration`. No route uses `SocketDeliveryStandby`. Creating a replacement stack over existing names will fail. Use a reviewed [CloudFormation resource import](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/import-resources-manually.html) for existing infrastructure.

- Check `GET /health`, the board, `/doc` and both transports. Replay `f2f3 e7e5 g2g4 d8h4` through the stateless contract. Expect `checkmate`, no legal replies and the same final FEN.
- Check drift and compare the four integration URIs, the SQS mapping and the DynamoDB stream mapping directly. The latter six are outside the automated drift report. Keep the stream checkpoint, failure queue and timer schedule intact.
- Keep prior ZIPs and the last successful template. For rollback, stage the previously verified packages and plan against the last compatible template. Review and apply through CloudFormation. Never roll back session data or replay the archive stream from a new mapping. The runtime resources have retain policies to protect the imported service. Stack deletion is not a rollback.
- Run `python tests/deployment.py` for offline deployment guards and `python tests/library.py` for the standalone example. CI validates templates and tests code without deploying.

## Measured limits and next rules checks

- The [perft comparison](benchmarks.md) measures move generation on one machine. It does not measure network time. In a separate 30-move 0.3 Chromium sample the median first visible frame was 8 ms, HTTP round trip 124 ms, confirmed frame 139 ms. The respective p95 values were 35, 148 and 160 ms. These are samples from one client. Preview can hide transport delay but cannot eliminate it.
- Entry checks reject structurally invalid or terminal starts. See the [FIDE coverage matrix](adjudication.md) for bounded dead-position analysis, intended claims and limitations of a supplied FEN.
- Protocol 1 allows 8 KiB and signed protocol 2 allows 12 KiB. Session writes update a checkpoint and carry a single UCI move. Undo reconstructs its checkpoint on demand. Signed sessions use DynamoDB with conditional writes and point-in-time recovery. See [capacity and deployment checks](release-1.0.md).
- The demo session layer uses a single primary shard, asynchronous replication and no eviction. A failover can lose a recent write. Active games are not durable event logs. The minute sweep scans at most 32 due games and 32 pending archives per run. Late notifications do not extend a clock. Monitor memory, queue age, archive lag and error rates before increasing traffic. Closed games remain in hot storage for 24 hours after acknowledgement. Unclosed untimed sessions expire after 24 hours of inactivity.
- At the observed regional node price of USD 0.0128 per hour per node, two nodes over 730 hours are about USD 18.69. Requests, compute, data, DNS and storage are additional. The USD 50 monthly target is not a hard cap. Check actual charges before expanding capacity.
- This is a practice deployment. Refresh in the same tab uses session credentials. There is no public account recovery or ranking system. Physical devices, assistive technology, sustained load and regional disaster recovery remain unverified.
