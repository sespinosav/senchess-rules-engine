# How Senchess works

[![Browser preview, API Gateway, Rust Lambda, DNS, TLS and logging](architecture.png)](architecture.svg)

[Open the scalable diagram](architecture.svg) · [Wire contract](contract.md) · [Measurements](benchmarks.md)

## Follow one move

1. **Open the board.** Route 53 resolves engine.senchess.io to the regional HTTP API in Northern Virginia. API Gateway terminates TLS with an ACM certificate. GET / returns the board. Lambda embeds the HTML, scripts, styles, fonts and artwork in the same build as the rules. The browser caches binary assets for a day.
2. **Choose a piece.** The initial POST /v1/play returns a position and legal moves. Selecting e2 filters that list locally. No extra request is needed for the destination dots.
3. **Play e4.** The browser starts the request and shows the move immediately if e2e4 appears in the last confirmed legal list. The preview can also move a castling rook, remove an en passant victim or display a promotion. The client holds a single pending move. Move history, timings and the next turn wait for the reply.
4. **Verify in Rust.** API Gateway invokes the ARM64 Lambda. It parses the request, reconstructs the position from the supplied starting FEN and ordered moves, verifies the new move and computes legal replies. It returns FEN, SAN, turn, check, draw state, legal destinations and two timers.
5. **Commit or restore.** The returned board replaces the preview. If confirmation fails, the browser restores the previous position and timings. Retry resends the same history and move. The server writes no game state, so replaying the request cannot duplicate a move.

The same handler accepts a text frame from the separate WebSocket API at `wss://4tfufg45ud.execute-api.us-east-1.amazonaws.com/live`. The web board uses HTTPS. A socket consumer should send one request at a time and reconnect with its last confirmed history. There is no shared match session behind either transport.

## Three different clocks

| Measurement | Boundary | Why it matters |
|---|---|---|
| Preview frame | Destination click to the first animation-frame callback observing the new piece | How soon the board can show the move. This is a pre-paint proxy. |
| Engine time | Final move lookup through next-state generation, SAN and draw checks | Rust cost of a single ply. The API also reports totalNs for setup and replay. |
| Round trip | Browser fetch through JSON body read | Includes transport and AWS handling. The board still waits for this before accepting another move. |

## Ownership and scaling

| Component | Responsibility | Failure boundary |
|---|---|---|
| [Browser](../web/app.js) | User-owned practice branch, provisional rendering and undo | Reload clears the branch. Save the current FEN to resume a position without its repetition history. |
| [API Gateway and Lambda](../infra/deploy.py) | Two stages, each configured for 25 requests/s and burst 60. Both invoke one stateless 512 MB function with a four-second timeout. | Requests may be throttled. There is no database, queue, VPC NAT or server affinity. Both stages share Lambda capacity. |
| [Protocol](../src/protocol.rs) | One envelope across transports, maximum 8 KiB and 512 plies | Rejects malformed moves and reports the first invalid ply. Starts a fresh repetition window after irreversible changes. |
| [Rules](../src/rules.rs) | Bitboards, attack masks, move generation, notation and adjudication | No AWS calls, ML models or external engine processes. Public callers control their histories, so this cannot settle a ranked game. |
| [Domain stack](../infra/domain.yaml) | DNS alias, regional hostname, TLS certificate and HTTP API mapping | Keep the ACM validation record. The AWS hostname remains useful for diagnosing DNS issues. |
| CloudWatch | Lambda logs retained for seven days and service metrics | Compare API Gateway Latency and IntegrationLatency with Lambda Duration and errors. Game state is never stored in a log for recovery. |

## Where to reduce delay next

- **Long device-to-region path.** Measure DNS, connection setup and reused requests from actual player regions. A nearby second regional stack with [latency-based routing](https://docs.aws.amazon.com/apigateway/latest/developerguide/api-gateway-basic-concept.html) is viable because requests are self-contained. Test before buying more infrastructure. A CDN for assets alone will not remove the POST round trip.
- **Repeated connections.** Reuse HTTPS or benchmark a warm WebSocket including reconnects. In this test the socket did not consistently shorten confirmation. Keep one transport per board session.
- **Long histories.** Reusing reply buffers and limiting repetition comparisons removes avoidable work. The full history is still replayed. If long games dominate, compare a signed checkpoint containing reversible history against this simple protocol.
- **Rapid consecutive moves.** A future WebAssembly build of the rules could offer local replies while confirmations are in flight. It would require branch reconciliation. Today one move is pending at a time.

## Release and recovery

Run [the local and deployed tests](../README.md#local-checks) before publishing. GitHub Actions verifies the build without AWS permissions. Deployment is manual. The two integrations use the unqualified Lambda function, so publishing new code changes both paths. To recover, rebuild the previous tag, redeploy the ZIP and verify GET /health, HTTPS, WebSocket and an offline retry. The domain stack remains unchanged.
