# Signed game API

[Run a live example](https://engine.senchess.io/doc) · [Runnable Python client](../web/owner.py) · [Schema](protocol.schema.json) · [Website adapter](contract.md)

![Signature checks and lifecycle](diagrams/ownership.svg)

## Start in three steps

1. Install `requests` and `pqcrypto==0.4.0`. Download [owner.py](https://engine.senchess.io/owner.py). Run `python owner.py` for a complete disposable game.
2. For your application, generate an ML-DSA-44 pair once on your backend and save it in a protected key store. Retain a backup. You control key custody, how to sign and who can submit moves. A different key cannot recover the game. There is no key-transfer route in this release.
3. Send each envelope to `POST https://engine.senchess.io/v1/play` with JSON content type or as one text frame over `wss://4tfufg45ud.execute-api.us-east-1.amazonaws.com/live`. Keep at most one outstanding operation per socket. No actor, player, invite, rating or role input is accepted in the signed command.

The authenticated identity is possession of a specific private key. It says nothing about the real-world identity or legal name of its controller. Any consumer can create a new game under their own key. Keys do not grant access to another consumer’s games. The test board is an independent consumer using a separate domain prefix, key and game namespace.

## Wire format

Protocol 2 uses the [FIPS 204 ML-DSA standard](https://csrc.nist.gov/pubs/fips/204/final). Signatures cover the whole inner request, including the game ID and revision when applicable. This application envelope uses ideas from [RFC 9421 on replay prevention](https://www.rfc-editor.org/rfc/rfc9421.html#section-7.2.2). It is a JSON protocol with its own signing format.

| Part | Encoding |
|---|---|
| payload | UTF-8 JSON text containing exactly request, issued_at and nonce. Serialize once. No duplicate keys. |
| issued_at | Unix time in milliseconds, valid within 60 seconds of server time |
| nonce | 16 new random bytes encoded as 32 lowercase hex characters |
| signed message | The ASCII bytes of `sanchess.rules.owner.v2`, one LF byte, then the exact UTF-8 payload. Pure ML-DSA-44 with an empty context. |
| public_key | Padded standard Base64 of the raw 1,312-byte public key |
| signature | Padded standard Base64 of the raw 2,420-byte signature |
| outer object | Exactly protocol (integer 2), public_key, signature and payload (a string). Total size up to 12 KiB. |
| owner_id | SHA-256 of the raw public key, lowercase hexadecimal. A fingerprint alone never grants access. |

The [Python example](../web/owner.py) produces the complete envelope. The commands below are the decoded request field. Responses show the relevant fields. The API returns the full snapshot under game and the authoritative server_time. The sample client returns only game.

| Command | Required fields beyond type | Behavior |
|---|---|---|
| game.create | None | Standard chess by default. Optional initial_fen and time_control. Returns revision 0. |
| sync.request | game_id | Get current state, including a finalized snapshot. Always send a fresh signature. |
| move.submit | game_id, revision, uci | Apply one legal move. Inspect board.moves_san, board.legal_moves and result. |
| draw.claim | game_id, revision | Claim now or include intended_uci. An incorrect formal declaration can commit that move and add time. |
| game.undo | game_id, revision | Pop one ply and its telemetry. Restore the turn-start clock snapshot, resume at server time and recompute the board. |
| game.finalize | game_id, revision | Permanently lock the current state. An unfinished board closes without a winner. |

```json
{"type":"game.create","initial_fen":"2K5/7q/2k5/8/8/8/8/8 b - - 7 4"}
```

```json
{"type":"move.submit","game_id":"<returned game_id>","revision":0,"uci":"h7h8"}
```

```json
{"type":"game.ended","game":{"status":"REVIEW","revision":1,"finalized":false,"board":{"status":"checkmate","is_checkmate":true,"checked_king_square":"c8","legal_moves":[],"moves_san":["Qh8#"]},"result":{"reason":"checkmate","winner":"black"}}}
```

Undo at revision 1 restores the initial board at revision 2. A delayed request for revision 0 is stale even though both have ply zero. Replay h7h8 at revision 2 and finalize at revision 3 to obtain revision 4. Only sync remains available. Checkmate, stalemate, flag fall or a successful draw claim alone cannot lock the record.

## Threat model and limits

- **Access control.** The private Lambda verifies each operation before dispatch. It checks ownership before returning a board or committing a change. The archive partition includes the verified fingerprint and game ID. Direct responses are never broadcast to board seats. This addresses [OWASP API object authorization](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/).
- **Replay and races.** An atomic Valkey script checks server time, enforces rate and reserves the nonce for 125 seconds. A compare-and-swap checks the entire previous room. Use a new nonce after timeout and sync before retrying a write. A lost create response can leave an orphan because there is no lookup by creation nonce.
- **Rate and input.** The two [API Gateway stages](https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-throttling.html) each target 25 requests/s with burst 60. These are best-effort stage limits. Stateful commands additionally use shared buckets per gateway source IP (12/s, burst 32), per verified direct owner (10/s, burst 24) and for creation per source (1/s, burst 12). The demo key gets 25/s, burst 60. HTTP 429 calls for exponential backoff with jitter. The stateless calculator cannot fetch a game.
- **Retention.** An unfinalized direct record expires seven days after its latest write or 24 hours after its clock deadline, whichever is later. The next authenticated request after flag fall returns a review result first. Read the new revision before finalizing. Finalization commits an immutable record in the hot store and queues a conditional DynamoDB write. The hot copy expires 24 hours after acknowledgement. Later reads use DynamoDB. The owner archive is separate from demo analytics. Active Valkey state and recent nonce records can be lost in a failover. This deployment has no cross-region durability guarantee.
- **Key boundary.** Only the website adapter uses the [encrypted SSM parameter](https://docs.aws.amazon.com/systems-manager/latest/userguide/secure-string-parameter-kms-encryption.html). Guest browser tokens authorize demo seats only. Keep tokens and invitations private. The browser retains them in tab storage, so same-origin script compromise is a risk. Direct owners must keep private keys off the website. HTTPS protects the connection. ML-DSA authenticates requests and does not encrypt them.
- **Failures.** HTTP 400 or 413 indicates malformed or oversized input. HTTP 403 is denied without a board. HTTP 409 covers REPLAY, STALE_REVISION, GAME_IN_REVIEW and GAME_ALREADY_FINISHED. HTTP 422 includes INVALID_INITIAL_FEN, INVALID_TIME_CONTROL and ILLEGAL_MOVE. A 503 can occur after a successful commit. Sync before proceeding. On a socket check the code field.
- **Evidence.** [Offline handler checks](../tests/guard.py) exercise wrong owners, stale proofs, changed payloads, duplicates, throttling, signed sockets and cold archive reads. [Integration checks](../tests/ownership.py) use a second signing implementation against the Rust verifier. A bounded cache retains 32 parsed public keys. Each signature still runs through verification. Local median verification including JSON and subprocess communication was 68.6 µs for one warm key versus 78.3 µs cycling 64 keys, 1,000 measured operations after 100 warm-ups per case. [Reproduce](../tools/verify_latency.py). This is an integration test, without independent certification or a penetration test.
