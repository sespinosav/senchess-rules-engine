"""Exercise only newly created synthetic games. Use a local endpoint for denial tests."""

import json, os, sys, requests
from websockets.sync.client import connect
from pathlib import Path

sys.path.insert(0, str(Path("web").resolve()))
from owner import envelope, ml_dsa_44

URL = os.environ["ENGINE_URL"] + "/v1/play"
key = ml_dsa_44.generate_keypair()
fen = "2K5/7q/2k5/8/8/8/8/8 b - - 7 4"


def post(q, expected=200):
    r = requests.post(URL, json=q, timeout=15)
    x = r.json()
    assert r.status_code == expected, (r.status_code, x.get("code"))
    return x


def signed(q, expected=200, keys=key):
    return post(envelope(q, keys), expected)


def run():
    local = "127.0.0.1" in URL
    cmd = dict(
        type="game.create",
        initial_fen=fen,
        time_control=dict(
            type="fischer", white_config=dict(initial_ms=300000, increment_ms=2000)
        ),
    )
    env = envelope(cmd, key)
    g = post(env)["game"]
    gid = g["game_id"]
    assert g["revision"] == 0 and "players" not in g
    sync = dict(type="sync.request", game_id=gid)
    if local:
        assert post(env, 409)["code"] == "REPLAY"
        other = ml_dsa_44.generate_keypair()
        for req in (sync, dict(type="game.finalize", game_id=gid, revision=0)):
            denied = signed(req, 403, other)
            assert denied["code"] == "UNAUTHORIZED_OWNER" and not denied.get("sync_fen")
        forged = envelope(sync, key)
        forged["payload"] += " "
        assert post(forged, 403)["code"] == "UNAUTHORIZED_OWNER"
    move = dict(type="move.submit", game_id=gid, revision=0, uci="h7h8")

    def check(g):
        assert g["board"]["status"] == "checkmate" and g["board"]["is_checkmate"]
        assert g["board"]["moves_san"] == ["Qh8#"] and g["board"]["legal_moves"] == []
        assert g["result"] == dict(winner="black", reason="checkmate")
        assert not g["finalized"] and g["status"] == "REVIEW"

    check(signed(move)["game"])
    undo = dict(type="game.undo", game_id=gid, revision=1)
    g = signed(undo)["game"]
    assert (
        g["board"]["fen"] == fen
        and g["revision"] == 2
        and g["clock"]["running_for"] == "b"
    )
    assert g["clock"]["black_ms"] == 300000
    assert signed(move, 409)["code"] == "STALE_REVISION"
    check(signed(dict(move, revision=2))["game"])
    final = dict(type="game.finalize", game_id=gid, revision=3)
    g = signed(final)["game"]
    assert g["finalized"] and g["revision"] == 4
    for q in (undo, move, final):
        assert signed(dict(q, revision=4), 409)["code"] == "GAME_ALREADY_FINISHED"
    assert signed(sync)["game"] == g
    if not local and os.getenv("ENGINE_WS"):
        with connect(os.environ["ENGINE_WS"]) as ws:
            ws.send(json.dumps(envelope(sync, key)))
            assert json.loads(ws.recv(timeout=10))["game"] == g
        print(
            "The same signed owner read the identical finalized snapshot over WebSocket"
        )
    print(
        "Signed create, Qh8#, timed undo, stale write, replayed move, immutable final and read passed"
    )


if __name__ == "__main__":
    run()
