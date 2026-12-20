# Senchess Rules Engine 1.0 · architecture and game lifecycle

[Play](https://engine.senchess.io) · [Command dictionary](contract.md) · [Examples](examples.json) · [Implementation plan](implementation.md)

[![Live architecture](architecture.png)](architecture.svg)

**The core contract is position + supplied move → new position or rejection.** Every legal destination is an option for the caller. The Rust library has no strategy, scoring, player directory, seat or network dependency. The following infrastructure belongs to the API and demonstration board. It is optional for library consumers.

The browser can preview a move immediately because the last confirmed position already contains the legal moves. The Rust WebAssembly module also checks the local preview when available. A signed game commits in DynamoDB. Demo rooms commit in Valkey. AWS runs the deployed system in us-east-1.

## Boundaries

| Component | Responsibility |
|---|---|
| Route 53, ACM, API Gateway | HTTPS for senchess.io and engine.senchess.io. The separate WebSocket API holds client sockets. Its live stage handles $connect, $disconnect and $default. Application commands share the default message route. |
| senchess-engine-v1 | Static board, styles, sprites and health over the HTTP default route. |
| senchess-delivery | POST /v1/play and socket messages. Validate the envelope, run stateless Rust locally or invoke the private room coordinator. Responses travel back on the requesting transport. Push peer snapshots with [post_to_connection](https://docs.aws.amazon.com/apigateway/latest/developerguide/apigateway-how-to-call-websocket-api-connections.html). |
| senchess-referee | A VPC Lambda runs [room coordination](../rooms/hot.py) and a local [Rust process](../src/bin/referee.rs). The private adapter verifies signed operations. Its demo branch also checks seats. The chess library receives position, moves and time data only. A warm process is an optimization. No Lambda owns a room. |
| ElastiCache for Valkey | Private primary and replica in separate zones. Transit and storage encryption, no eviction, automatic failover. Security groups restrict access to the referee. The non-VPC delivery function handles AWS API calls to avoid a NAT gateway. |
| SQS, EventBridge, senchess-cpu, senchess-sweep | Schedule short clock deadlines and retry due timers and archives. No queue may inject a move. |
| DynamoDB, Streams, senchess-analytics, S3, Glue, Athena | Transactional game, history records. A stream worker produces private Snappy Parquet by UTC completion date and mode. |

## Signed owner path

![Owner request lifecycle](diagrams/ownership.svg)

The [owner protocol](ownership.md) accepts consumer-signed envelopes on both transports. The private coordinator checks the source bucket, verifies the exact signed bytes through a dedicated Rust adapter and atomically checks time, nonce and per-key limits in Valkey. The [owner dispatcher](../rooms/owned.py) gates both reads and writes against the stored fingerprint. It has no seat enrollment or peer fan-out. The game key starts with og_. Clock flags are settled on observation. The private referee uses a [gateway endpoint](../infra/sessions.yaml) to reach senchess-sessions. [Strong reads and conditional writes](../rooms/sessions.py) compare the holder, revision and lock flag. A conflict causes the dispatcher to read again and recheck authorization. A successful response follows the write. Rotation and finalization use the same path. The dedicated table has point-in-time recovery and no analytics stream.

The session stores the latest FEN plus exact normalized positions since the last irreversible move. A normal update computes one transition. Undo replays the remaining prefix and restores the turn-start clock. This bounds the repetition work. Compressing and transmitting the complete history still costs more as games grow. Snapshots larger than 350,000 compressed bytes use immutable numbered references with unique part IDs and a single transaction. Superseded active parts expire. [DynamoDB transaction limits](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/transaction-apis.html) and transport limits still apply.

The test site is its own consumer. Its delivery Lambda loads one encrypted demo signing seed from Parameter Store with a scoped role. A different message prefix, pinned public key, gm_ namespace and the board adapter keep guest credentials separate from direct owner games. The following diagrams describe this demo path.

## From request to state

```text
Client           Delivery             Referee + Rust            Valkey
  | game.create ---->| verify envelope ---->|                       |
  |                  |                     |--- TIME + GET ------->|
  |                  |                     |<-- now, empty --------|
  |                  |                     | check FEN and clocks  |
  |                  |                     |--- CAS + schedule --->|
  |<-- game.created -|<--- game + private --|                       |
  | sync.request --->|                     |--- bind socket ------>|
  |<-- sync.state ---|<--------------------|                       |
  |                  |                     |                       |
Black -- game.join ->|--- invite + seat -->|--- CAS + start ------>|
Black <- game.started|<--------------------|                       |
White <- WS push ----|    public game only                         |
```

Create issues a gm_ UUID and a new gst_ UUID and bearer token unless valid existing credentials are supplied. The creator chooses White, Black or a server-randomized color. In free play the creator plays both colors. A custom position can begin with Black, regardless of who controls that side. A two-seat invitation grants only the vacant seat and is consumed on join. The private wrapper stores the invite, expected actor, peers, disconnect deadlines, idle deadline and game state. Tokens live separately under actor keys. An actor ID alone never authenticates a returning player. The UI puts the invite in a URL fragment and removes it on join. Keep invites private until consumed.

```text
Board -- move.submit (game, seat, expected ply, UCI) --> delivery
  |     preview one move                                |
  |                                      private Lambda A or B
  |                                           | read.lua -> TIME + old room
  |                                           | validate actor, deadline, turn, ply
  |                                           | Rust update, legal mask, SAN, clock
  |                                           | store.lua -> compare old bytes
  |                                           | conflict -> reread, retry up to 5
  |                                           | commit -> state + next due score
  |<--- move.accepted / game.ended / error --------------|
Peer <-- public snapshot via API Gateway -----------------|
```

[read.lua](../rooms/read.lua) samples Valkey TIME and the current record together. Registered Lua scripts run through EVALSHA with reload on cache miss. [store.lua](../rooms/store.lua) compares the old serialized record, commits the new record and updates the deadline index and socket binding atomically on the primary. Rust computes the proposed clock outside the script. The guarded commit includes clock, board, ply, hashes, telemetry and status together. A losing writer cannot publish its stale proposal. Time is charged at the successful attempt's read. Network delay before that read counts. The client timestamp never sets the clock.

A connection binds on an authenticated command. The reverse key ws:{connectionId} points to the room and actor for 7,500 seconds. The room tracks the latest socket per actor. Use one socket per active seat. A disconnect superseded by a new binding is ignored. A current disconnect starts 90 seconds of grace for active non-correspondence two-seat rooms. Reconnect and send sync.request to cancel the grace period. HTTP presence reflects the last request. Socket delivery is best effort. On a lost response fetch a fresh snapshot before deciding whether a move needs retrying.

## Clocks and endings

```text
Client A -> move.submit e2e4 -> referee -> black to move
Sync     -> sync.request      -> referee -> black to move
Client B -> move.submit c7c5 -> referee -> white to move

deadline <= 15 min -> delayed SQS message --+
EventBridge each minute -> due ZSET scan --+-> tick -> TIME -> check earliest deadline
any incoming command ----------------------+                   |
                                           expired -> game.ended -> REVIEW
                                           early   -> keep current deadline

close / mate / draw / flag -> REVIEW -> undo returns to play
demo game.finalize -> immutable CAS + pending_archive
    -> DynamoDB transaction -> acknowledgement -> 24 h hot retention
            | failure -> minute sweep retries with same game key
            +-> INSERT stream -> Parquet -> projected Athena table
```

Each active room has one score in game_timeouts. Its value is the earliest applicable flag, abandonment or idle cutoff. A delayed message carries a game ID. The referee rechecks current state so old timers cannot flag a new turn. A move at the deadline loses on time before receiving an increment. A late sweep can delay the notification. The cutoff stays fixed. See [eight clock definitions and per-side overrides](contract.md#clock-dictionary).

Each side's stage counter starts at zero. For a custom FEN the control starts fresh from ply zero. The supplied halfmove and fullmove counters affect chess rules and notation. Prior repetition history and previous clock usage cannot be reconstructed from FEN alone. Position hashes include actionable en passant rights. Rust uses exact position equality in the reversible history to decide repetition. Threefold and fifty moves are claimable on the current board or by declaring an eligible legal move. Fivefold and 75 moves are automatic, with checkmate taking precedence. See [FIDE Laws of Chess, articles 5, 6 and 9](https://handbook.fide.com/chapter/E012023) and the [coverage limits](implementation.md).

## Formal transitions

CREATED is transient within creation. Guards are evaluated against authenticated state after expiry checks. A failed guard returns an error without applying the proposed move. A successful administrative ending stops the clock and clears any offer.

| Current | Event | Guard | Next | Emission |
|---|---|---|---|---|
| Absent | game.create | Playable standard or supplied FEN, valid configuration and seats | CREATED | Internal only |
| CREATED | Initialize two seats | One vacant seat | WAITING_FOR_OPPONENT | game.created, private invite |
| CREATED | Initialize solo | Playable position | IN_PROGRESS | game.created |
| WAITING_FOR_OPPONENT | game.join | Valid invite, authorized distinct seat | IN_PROGRESS | game.started |
| IN_PROGRESS | move.submit | Legal, timely, correct ply, nonterminal | IN_PROGRESS | move.accepted |
| IN_PROGRESS | offer_draw | Two seats, no offer | DRAW_OFFERED | draw.offered |
| DRAW_OFFERED | decline_draw | Opposite seat declines | IN_PROGRESS | draw.declined |
| DRAW_OFFERED | move.submit | Recipient plays a legal nonterminal move | IN_PROGRESS | move.accepted, offer cleared |
| DRAW_OFFERED | move.submit | Sender plays a legal nonterminal move | DRAW_OFFERED | move.accepted, offer retained |
| DRAW_OFFERED | accept_draw | Opposite seat after both colors moved | REVIEW | game.ended, draw_agreement |
| IN_PROGRESS or REVIEW | takeback_request | Free play with history and current revision | IN_PROGRESS | sync.state |
| Any started active state | Incorrect formal claim | Authorized, current ply, valid intended move if given | Result of declared move or same board, offer in two-seat play | claim_rejected and penalty_ms on the reply |
| Any started active state | Legal terminal move, claim_draw, resign, flag or abandonment | Rules verdict, current or intended claim by moving seat, authorized resignation or due deadline | REVIEW | game.ended |
| Any active free play | close_analysis or idle | Player closes or untimed idle reaches 24 h | REVIEW | game.ended, analysis_closed |
| Any nonterminal room | abort or idle | Fewer than two plies for explicit abort, or 24 h idle without a clock deadline outside free play | REVIEW | game.ended, abort |
| Any active state | Disconnect or rebind | Current socket or valid credentials | Same until grace expiry | Presence snapshot or sync.state |
| IN_PROGRESS or REVIEW | game.finalize | Free play or the invitation creator after a result, matching revision | FINISHED | game.finalized |
| FINISHED or legacy ABORTED | sync.request or mutation | Authorized within retention | Unchanged | sync.state or GAME_ALREADY_FINISHED |
| Any | Invalid start, seat, action, move, turn or ply | Guard fails | Unchanged or absent | [Error contract](contract.md#rejections-and-recovery) |

## Archive and analytics

The finalized demo game is stored at pk = game_id in senchess-history. Query the actor-history GSI by actor_id and ended_at for history. One row per distinct participant prevents duplicate solo entries. The game and history rows share one conditional TransactWriteItems operation. A game already written is acknowledged without inserting another archive. No rankings are computed.

Only game rows produce Parquet. Object keys end in the game ID, making stream replay overwrite the same object. An empty game has one metadata row with null ply. Partition filtering bounds reads. The following query counts games separately from moves.

```sql
SELECT mode, is_custom_fen, count(DISTINCT game_id) AS games, count(uci) AS plies
FROM senchess.moves
WHERE year='2026' AND month='12' AND day='20'
GROUP BY mode, is_custom_fen
```
