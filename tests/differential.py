"""Run with python-chess in an isolated QA environment after building examples/replay."""

import chess, json, random, subprocess

rng = random.Random(4711)
child = subprocess.Popen(
    ["target/release/examples/replay"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    text=True,
)
count = 0
for _ in range(60):
    game = chess.Board()
    for turn in range(160):
        if game.is_game_over():
            break
        move = rng.choice(list(game.legal_moves))
        child.stdin.write(
            json.dumps(dict(protocol=1, fen=game.fen(en_passant="fen"), uci=move.uci()))
            + "\n"
        )
        child.stdin.flush()
        reply = json.loads(child.stdout.readline())
        san = game.san(move)
        game.push(move)
        assert reply.get("fen") == game.fen(en_passant="fen"), (reply, game.fen())
        assert reply["san"] == [san], (reply, san)
        if not game.is_game_over():
            assert set(reply["legal"]) == {m.uci() for m in game.legal_moves}, reply
        count += 1
child.stdin.close()
assert child.wait() == 0
print(count, "positions passed")
