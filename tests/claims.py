"""Exercise formal draw claims over the room API with synthetic test positions."""

from rooms import post, auth


def create(fen=None, clock=False):
    opts = {}
    if fen:
        opts["initial_fen"] = fen
    if clock:
        opts["time_control"] = {
            "type": "fischer",
            "white_config": {"initial_ms": 300000, "increment_ms": 2000},
        }
    return auth(post("game.create", **opts))


def submit(a, ply, uci):
    return post("move.submit", **a, ply=ply, uci=uci)["game"]


def claim(a, ply, uci):
    return post("game.action", **a, action="claim_draw", ply=ply, intended_uci=uci)


def run():
    a = create()
    for ply, uci in enumerate("g1f3 g8f6 f3g1 f6g8 g1f3 g8f6 f3g1".split()):
        g = submit(a, ply, uci)
    assert g["board"]["claim_moves"] == {"f6g8": ["threefold"]}
    assert claim(a, 6, "f6g8")["code"] == "STALE_PLY"
    assert claim(a, 7, "f6g1")["code"] == "ILLEGAL_MOVE"
    end = claim(a, 7, "f6g8")["game"]
    assert end["result"]["reason"] == "threefold_repetition"
    assert end["board"] == g["board"]
    a = create("7k/8/8/8/8/r7/4P3/R3K3 w - - 99 56", True)
    g = claim(a, 0, "a1a2")["game"]
    assert g["result"]["reason"] == "fifty_move_rule" and g["board"]["ply"] == 0
    assert g["clock"]["running_for"] is None and g["clock"]["black_ms"] == 300000
    a = create(clock=True)
    d = claim(a, 0, "e2e4")
    assert d["claim_rejected"] and d["penalty_ms"] == 60000
    assert (
        d["game"]["board"]["moves_uci"] == ["e2e4"] and d["clock"]["black_ms"] == 360000
    )
    assert claim(a, 0, "e2e4")["code"] == "STALE_PLY"
    post("game.action", **a, action="close_analysis")
    a = create("7k/8/8/p1p1p1p1/2P1P1P1/P7/8/K7 w - - 0 1")
    assert submit(a, 0, "a3a4")["result"] == {
        "reason": "dead_position",
        "winner": "draw",
    }
    w = post("game.create", mode="pvp")
    a = auth(w)
    b = auth(post("game.join", game_id=a["game_id"], invite=w["invite"]))
    assert (
        post("game.action", **a, action="offer_draw")["game"]["draw_offer"][
            "expires_at"
        ]
        is None
    )
    assert post("game.action", **b, action="accept_draw")["code"] == "INVALID_ACTION"
    assert submit(a, 0, "e2e4")["draw_offer"] is not None
    assert submit(b, 1, "e7e5")["draw_offer"] is None
    post("game.action", **a, action="resign")
    print(
        "Intended claims, illegal and duplicate submissions, penalty, dead position and offer guards passed"
    )


if __name__ == "__main__":
    run()
