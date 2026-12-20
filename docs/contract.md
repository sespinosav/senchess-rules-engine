# Senchess practice protocol v1

POST /v1/play with application/json, or send the same JSON frame to the WebSocket root. Exactly one response per request. Send sequentially. Reconnect by resending the last request. GET /health for readiness.

```json
{"protocol":1,"moves":["e2e4","e7e5"],"uci":"g1f3"}
```

- Optional fen is a six-field standard chess starting snapshot. Default is the initial position. Prior repetition history is unknown. Optional moves is an ordered UCI prefix (default empty). Optional uci appends one move. Omit both for a new game. Promotions require q/r/b/n. Maximum 512 total plies and 8192 body bytes. No client-supplied legal lists.
- Success returns protocol, fen, sideToMove, version (ply count), legal (UCI array), check, status (playing, checkmate, stalemate, insufficient, fivefold, seventyFive), claimable (threefold and/or fiftyMove), san (ordered array), engineNs (last move validation, SAN and next state generation in nanoseconds, null for queries), totalNs (rules including setup and replay). Network timing is client-side.
- Error envelope includes code and optional one-based ply. HTTP 400 BAD_REQUEST, 413 LIMIT, 422 INVALID_FEN, ILLEGAL_MOVE or GAME_OVER. WS uses the same body. Transport limits and throttling may return gateway errors. Retry unchanged on disconnect, 429 or 5xx with bounded backoff.
- Pure function apart from timings. Each consumer owns its branch. Undo removes one ply. No clocks, persistence, scoring, multiplayer seats, evaluation or server-side match mutation. A future ranked authority needs authenticated seats, expectedVersion and transactional command receipts before enabling writes. Keep /v1/play unranked.
