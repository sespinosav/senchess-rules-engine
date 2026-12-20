"""Stream only moves from the first 1000 full standard PGNs on stdin."""
import chess.pgn
import json
import sys

for i in range(1000):
    game = chess.pgn.read_game(sys.stdin)
    assert game and not game.errors and game.board().fen() == chess.STARTING_FEN
    board = game.board()
    moves, san = [], []
    for move in game.mainline_moves():
        san.append(board.san(move))
        moves.append(move.uci())
        board.push(move)
    print(json.dumps([moves, san, board.fen(en_passant="fen")]))
