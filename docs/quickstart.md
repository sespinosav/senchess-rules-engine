# Sanchess Rules Engine · quickstart

[Open the board](https://engine.senchess.io) · [Examples with real responses](examples.json) · [Field dictionary](contract.md) · [Schema](protocol.schema.json)

For integrations, follow the [interactive guide](https://engine.senchess.io/doc) and [signed owner API](ownership.md). The guest examples below use the website consumer.

## Try the test board

1. The initial board is untimed. Choose **Clock** above the board on a phone or beside it on a larger display. Choose **3 + 2**, **5 + 3**, **10 min**, or select a clock type and enter your own values. Confirm with **Start game**. A clock change starts a new session from the displayed position. It does not change an active game's time control.
2. For a custom game, open **Position / FEN**. Use **Paste FEN** to jump to the input or clear the board, select pieces and place them. Include both kings. Choose the side to move and any castling rights. Choose **Start as → Choose opponent & clock…** to configure the clock after loading the position.
3. Select a piece and a marked destination. A gray origin and a moving, translucent piece show that confirmation is pending. The last confirmed history stays intact. A rejected move restores the board. Use **Sound** to mute or enable cues.
4. Open **API** to inspect the latest request and response. Credentials and invitations are hidden. Refreshing the same tab can recover an active session.

5. Choose **White**, **Black** or **Random**. In free play this sets orientation. In an invitation it assigns a seat.
6. Paste `2K5/7q/2k5/8/8/8/8/8 b - - 7 4` and move h7 to h8. Expect **Checkmate** and **Black wins**. Try **Undo**, repeat the move and confirm **Finalize game**. The board stays readable and cannot be edited again.

## Start from the standard position

Send JSON to **POST https://engine.senchess.io/v1/play**.

```json
{"protocol":1,"type":"game.create","mode":"free_play"}
```

Expect game.created with game.board.ply equal to 0 and clock set to null. Keep game.game_id, actor_id and token from the response. Replace the placeholders below with those three values.

```json
{"protocol":1,"type":"move.submit","game_id":"<game_id>","actor_id":"<actor_id>","token":"<token>","ply":0,"uci":"e2e4"}
```

The response includes move.accepted, ply 1, SAN e4, the new FEN and legal replies for Black. A stale submission cannot advance the same position again. Reconcile any uncertain response with sync.request.

## Set a position and a clock

```json
{
  "protocol":1,
  "type":"game.create",
  "initial_fen":"r1bq3k/pp4pp/8/3pN3/3P4/8/PP3PPP/R2Q2K1 w - - 0 1",
  "time_control":{"type":"fischer","white_config":{"initial_ms":300000,"increment_ms":2000}}
}
```

Black inherits White's five minutes and two-second bonus. Add black_config inside time_control to override it. Play e5f7. Expect SAN Nf7+, in_check true and checked_king_square h8. The board highlights that square in red.

## Try a draw claim

Start with `7k/8/8/8/8/r7/4P3/R3K3 w - - 99 56`. Choose **Claim draw → Declare a1a2**. Moving the rook would bring the counter to 100 plies. The accepted claim leaves the rook on a1. Capturing on a3 or moving the pawn resets the counter and does not qualify.

## Inspect without storing a game

```json
{"protocol":1,"moves":["e2e4","e7e5"],"uci":"g1f3"}
```

The integer protocol selects the JSON version. The moves array lists prior turns and uci is the proposed move. The result is e4, e5, Nf3 with Black to move. Omit type for this stateless calculation. Use fen instead of initial_fen here. To inspect a terminal board, supply fen without uci. Opening a room requires a playable position. Missing kings, impossible castling rights and other invalid starts return HTTP 422 with INVALID_INITIAL_FEN.
