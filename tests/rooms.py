"""Opt-in tests against an isolated practice deployment. Uses synthetic actors."""

import os, requests, concurrent.futures, time, json
from pathlib import Path
from jsonschema import Draft202012Validator
from websockets.sync.client import connect

spec = json.loads(Path("docs/protocol.schema.json").read_text())
Draft202012Validator.check_schema(spec)


def validate(data, kind):
    assert Draft202012Validator({**spec, "$ref": "#/$defs/" + kind}).is_valid(
        data
    ), kind


url = os.environ["ENGINE_URL"] + "/v1/play"


def post(kind, **kw):
    q = dict(protocol=1, type=kind, **kw)
    validate(q, "Ingress")
    r = requests.post(url, json=q, timeout=20)
    x = r.json()
    if r.status_code >= 500:
        raise ValueError((r.status_code, x.get("code")))
    validate(x, "Response")
    return x


def auth(r):
    return dict(game_id=r["game"]["game_id"], actor_id=r["actor_id"], token=r["token"])


def rules():
    for pair in json.loads(Path("docs/examples.json").read_text()):
        validate(pair["request"], "Ingress")
        validate(pair["response"], "Response")
    r = requests.post(
        url, json={"protocol": 1, "type": "game.create", "rated": True}, timeout=15
    )
    assert r.json()["code"] == "INVALID_ACTION"
    r = post(
        "game.create",
        initial_fen="4k3/4p3/8/8/8/8/8/4K3 b - - 0 20",
        time_control=dict(
            type="fischer",
            white_config=dict(initial_ms=60000, increment_ms=1000),
            black_config=dict(initial_ms=30000, increment_ms=2000),
        ),
    )
    a = auth(r)
    assert r["game"]["clock"]["running_for"] == "b" and r["game"]["board"]["ply"] == 0
    g = post("move.submit", **a, ply=0, uci="e7e5")["game"]
    assert (
        g["clock"]["running_for"] == "w"
        and g["clock"]["white_ms"] == 60000
        and 0 < g["clock"]["black_ms"] <= 32000
    )
    post("game.action", **a, action="close_analysis")
    r = post(
        "game.create",
        initial_fen="7k/8/8/8/8/8/4Q3/4K1n1 w - - 0 1",
        time_control=dict(type="sudden_death", white_config=dict(initial_ms=1400)),
    )
    time.sleep(2.2)
    assert post("sync.request", **auth(r))["game"]["result"] == {
        "winner": "draw",
        "reason": "timeout",
    }
    a = auth(post("game.create"))
    for i, u in enumerate(["g1f3", "g8f6", "f3g1", "f6g8"] * 2):
        g = post("move.submit", **a, uci=u, ply=i)["game"]
    assert g["board"]["claimable"] == ["threefold"]
    assert (
        post("game.action", **a, action="claim_draw")["game"]["result"]["reason"]
        == "threefold_repetition"
    )
    print(
        "Traces, asymmetric clock, insufficient material on timeout and threefold claim passed",
        flush=True,
    )


def run():
    rules()
    for fen in [
        "8/8/8/8/8/8/8/8 w - - 0 1",
        "8/8/8/8/8/8/8/K6k w - - 0 1",
        "7k/8/8/8/8/8/8/R6K w K - 0 1",
    ]:
        assert post("game.create", initial_fen=fen)["code"] == "INVALID_INITIAL_FEN"
    print("invalid starts passed", flush=True)
    r = post(
        "game.create", initial_fen="r1bq3k/pp4pp/8/3pN3/3P4/8/PP3PPP/R2Q2K1 w - - 0 1"
    )
    a = auth(r)
    assert post("move.submit", **a, uci="a7a5", ply=0)["code"] == "ILLEGAL_MOVE"
    assert (
        post("sync.request", **{**a, "token": "wrong"})["code"] == "UNAUTHORIZED_ACTOR"
    )
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        replies = list(
            pool.map(lambda _: post("move.submit", **a, uci="e5f7", ply=0), range(2))
        )
    assert sorted(x.get("code", "ok") for x in replies) == ["STALE_PLY", "ok"]
    x = next(x for x in replies if "game" in x)
    assert x["san"] == "Nf7+" and x["checked_king_square"] == "h8"
    post("game.action", **a, action="close_analysis")
    print("race, auth, check and close passed", flush=True)
    r = post("game.create", mode="pvp")
    w = auth(r)
    with connect(os.environ["ENGINE_WS"]) as ws:
        ws.send(json.dumps(dict(protocol=1, type="sync.request", **w)))
        assert (
            json.loads(ws.recv(timeout=10))["game"]["status"] == "WAITING_FOR_OPPONENT"
        )
        b = auth(post("game.join", game_id=w["game_id"], invite=r["invite"]))
        assert json.loads(ws.recv(timeout=10))["type"] == "game.started"
        assert post("move.submit", **b, uci="e7e5", ply=0)["code"] == "OUT_OF_TURN"
        ws.send(
            json.dumps(dict(protocol=1, type="move.submit", **w, ply=0, uci="e2e4"))
        )
        assert json.loads(ws.recv(timeout=10))["type"] == "move.accepted"
        assert post("move.submit", **b, ply=1, uci="c7c5")["type"] == "move.accepted"
        assert json.loads(ws.recv(timeout=10))["type"] == "move.accepted"
        assert post("game.action", **b, action="offer_draw")["type"] == "draw.offered"
        assert json.loads(ws.recv(timeout=10))["type"] == "draw.offered"
        assert (
            post("game.action", **w, action="accept_draw")["game"]["result"]["reason"]
            == "draw_agreement"
        )
    print("PvP, WS broadcast and agreement passed", flush=True)
    r = post(
        "game.create",
        time_control={"type": "sudden_death", "white_config": {"initial_ms": 1800}},
    )
    time.sleep(2.1)
    x = post("sync.request", **auth(r))
    assert x["game"]["result"] == {"winner": "black", "reason": "timeout"}
    print("timeout passed", flush=True)
    r = post("game.create", mode="pve")
    a = auth(r)
    assert r["game"]["status"] == "WAITING_FOR_OPPONENT"
    assert post("move.submit", **a, ply=0, uci="e2e4")["code"] == "GAME_NOT_ACTIVE"
    b = auth(post("game.join", game_id=a["game_id"], invite=r["invite"]))
    post("move.submit", **a, ply=0, uci="e2e4")
    assert post("sync.request", **a)["game"]["board"]["moves_uci"] == ["e2e4"]
    assert post("move.submit", **b, ply=1, uci="c7c5")["game"]["board"][
        "moves_uci"
    ] == ["e2e4", "c7c5"]
    post("game.action", **a, action="resign")
    print("External seats and explicit submissions passed")


if __name__ == "__main__":
    run()
