"""Shared state transitions. Only the board adapter supplies optional seat metadata."""

import json, uuid, secrets, re, hmac
from engine import rust

opposite = {"w": "b", "b": "w"}
side = {"w": "white", "b": "black"}
terminal = {"REVIEW", "FINISHED", "ABORTED"}


def encode(obj):
    return json.dumps(obj, separators=(",", ":"))


def uid(prefix):
    return prefix + "_" + str(uuid.uuid4())


def token():
    return secrets.token_urlsafe(32)


def eq(a, b):
    return (
        isinstance(a, str)
        and isinstance(b, str)
        and a.isascii()
        and b.isascii()
        and hmac.compare_digest(a, b)
    )


def player(actor):
    engine = bool(actor and actor.startswith("bot_"))
    return dict(
        actor_id=actor,
        type="engine" if engine else "human",
        connected=bool(actor),
        rating=None,
        engine_profile=actor[4:] if engine else None,
    )


def error(code, g=None, now=None):
    b = g["board"] if g else {}
    return {
        "body": dict(
            type="error",
            code=code,
            game_id=g["game_id"] if g else None,
            sync_fen=b.get("fen"),
            ply=b.get("ply"),
            in_check=b.get("in_check"),
            checked_king_square=b.get("checked_king_square"),
            clock=g.get("clock") if g else None,
            server_time=now,
        )
    }


def board(x, moves, hashes):
    fen, turn, _, _, half, full = x["fen"].split()
    return dict(
        fen=x["fen"],
        turn=turn,
        status=x["status"],
        is_checkmate=x["status"] == "checkmate",
        ply=len(moves),
        fullmove_number=int(full),
        halfmove_clock=int(half),
        moves_uci=moves,
        moves_san=x["san"],
        position_hashes=hashes,
        in_check=x["check"],
        checked_king_square=x["checked_king_square"],
        legal_moves=x["legal"],
        claimable=x["claimable"],
        claim_moves=x["claim_moves"],
    )


def finish(r, now, why, winner=None):
    g = r["state"]
    if g["clock"] and g["clock"]["running_for"]:
        t = rust(
            dict(
                time_control=g["time_control"], now=now, clock=g["clock"], commit=False
            )
        )
        g["clock"] = t["clock"]
    g.update(
        status="REVIEW",
        ended_at=now,
        draw_offer=None,
        result=dict(winner=winner, reason=why),
    )
    r["deadline"] = None
    r["offline"] = {}


def finalize(r, now):
    g = r["state"]
    if g["status"] != "REVIEW":
        finish(r, now, "analysis_closed")
    g.update(status="FINISHED", finalized=True, finalized_at=now)


def status(g):
    if g["draw_offer"]:
        return "DRAW_OFFERED"
    return "IN_PROGRESS"


def begin(r, now):
    g = r["state"]
    init = rust(dict(time_control=g["time_control"], now=now, turn=g["board"]["turn"]))
    if init is None:
        return False
    g.update(started_at=now, status=status(g), clock=init["clock"])
    r["deadline"] = init["deadline"]
    return True


def create(q, now, actor):
    mode = q.get("mode", "free_play")
    if mode not in ["pvp", "pve", "free_play"] or type(q.get("rated", False)) != bool:
        return None, "INVALID_ACTION"
    if q.get("rated"):
        return None, "INVALID_ACTION"
    choice = q.get("creator_color", "white")
    if choice not in ("white", "black", "random") or (
        choice != "white" and "players" in q
    ):
        return None, "INVALID_ACTION"
    if choice == "random":
        choice = secrets.choice(("white", "black"))
    players = q.get("players", {})
    if (
        not isinstance(players, dict)
        or set(players) - {"white", "black"}
        or players.get("white", actor) != actor
    ):
        return None, "UNAUTHORIZED_ACTOR"
    black = players.get("black")
    if (mode == "free_play" and black not in (None, actor)) or (
        mode != "free_play"
        and black is not None
        and (not valid_actor(black) or black == actor)
    ):
        return None, "INVALID_ACTION"
    fen = q.get("initial_fen")
    if "initial_fen" in q and (
        not isinstance(fen, str)
        or not re.fullmatch(
            r"[prnbqkPRNBQK1-8/]+ [wb] (?:-|K?Q?k?q?) (?:-|[a-h][36]) [0-9]+ [1-9][0-9]*",
            fen,
        )
        or "  " in fen
    ):
        return None, "INVALID_INITIAL_FEN"
    code, x = rust(dict(protocol=1, fen=fen))
    if code != 200 or x["status"] != "playing":
        return None, "INVALID_INITIAL_FEN"
    tc = q.get("time_control", {"type": "unlimited"})
    if tc is None:
        tc = {"type": "unlimited"}
    if not isinstance(tc, dict) or not isinstance(tc.get("type"), str):
        return None, "INVALID_TIME_CONTROL"
    tc.setdefault("white_config", {})
    tc.setdefault("black_config", tc["white_config"])
    if not isinstance(tc["black_config"], dict):
        return None, "INVALID_TIME_CONTROL"
    g = dict(
        game_id=uid("gm"),
        mode=mode,
        rated=q.get("rated", False),
        status="CREATED",
        revision=0,
        finalized=False,
        finalized_at=None,
        creator_color=choice,
        created_at=now,
        updated_at=now,
        started_at=None,
        ended_at=None,
        initial_fen=x["fen"],
        is_custom_fen=fen is not None,
        players=dict(
            white=player(actor),
            black=player(actor if mode == "free_play" else None),
        ),
        board=board(x, [], [x["position_hash"]]),
        time_control=tc,
        clock=None,
        draw_offer=None,
        move_telemetry=[],
        result=dict(winner=None, reason=None),
    )
    if actor is None:
        for key in ("players", "creator_color", "rated", "mode"):
            g.pop(key)
    elif choice == "black" and mode != "free_play":
        g["players"] = {"white": player(None), "black": player(actor)}
    r = dict(
        clocks=[],
        prior=[],
        state=g,
        deadline=None,
        invite=token() if mode != "free_play" else None,
        expected=black,
        peers={},
        offline={},
        idle=now + 86400000,
    )
    if not begin(r, now):
        return None, "INVALID_TIME_CONTROL"
    if mode != "free_play":
        g.update(status="WAITING_FOR_OPPONENT", started_at=None)
        if g["clock"]:
            g["clock"]["running_for"] = None
        r["deadline"] = None
    return r, None


def valid_actor(a):
    return isinstance(a, str) and bool(
        re.fullmatch(
            r"(?:(?:gst|usr)_[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|bot_[a-z0-9]{1,32}_[a-z0-9_]{1,48})",
            a,
        )
    )


def decisive_result(g, color):
    # Rules own the material test. No participant data enters the calculation.
    can_mate = rust(dict(mating_side=color, fen=g["board"]["fen"]))
    if can_mate is None:
        raise ValueError("invalid position in stored room")
    g["mate_evidence"] = can_mate
    return "draw" if can_mate == "impossible" else side[color]


def expire(r, now):
    g = r["state"]
    if g["status"] in terminal:
        return False
    first_offline = min(r["offline"].values(), default=None)
    if (
        r["deadline"] is not None
        and now >= r["deadline"]
        and (first_offline is None or r["deadline"] <= first_offline)
    ):
        turn = g["board"]["turn"]
        other = opposite[turn]
        finish(r, r["deadline"], "timeout", decisive_result(g, other))
        return True
    for color, due in sorted(r["offline"].items(), key=lambda pair: pair[1]):
        if now >= due:
            finish(r, due, "abandonment", side[opposite[color]])
            return True
    if r["deadline"] is None and now >= r["idle"]:
        finish(
            r,
            now,
            "analysis_closed" if g.get("mode", "free_play") == "free_play" else "abort",
        )
        return True
    if (
        g["draw_offer"]
        and g["draw_offer"]["expires_at"] is not None
        and now >= g["draw_offer"]["expires_at"]
    ):
        g["draw_offer"] = None
        g["status"] = status(g)
        return True
    return False


def advance(r, q, now, color):
    g = r["state"]
    b = g["board"]
    turn = b["turn"]
    if color != turn:
        return "OUT_OF_TURN"
    if type(q.get("ply")) != int or q["ply"] != b["ply"]:
        return "STALE_PLY"
    u = q.get("uci")
    if not isinstance(u, str) or u not in b["legal_moves"]:
        return "ILLEGAL_MOVE"
    if "prior" in r:
        code, x = rust(dict(checkpoint=b["fen"], prior=r["prior"], uci=u))
        if code == 200:
            x["san"] = b["moves_san"] + x["san"]
    else:
        code, x = rust(dict(checkpoint=g["initial_fen"], moves=b["moves_uci"], uci=u))
    if code != 200:
        return x["code"]
    elapsed = now - (
        g["clock"]["last_move_at"]
        if g["clock"]
        else (
            g["move_telemetry"][-1]["server_received_at"]
            if b["ply"]
            else g["started_at"]
        )
    )
    if g["clock"]:
        t = rust(
            dict(
                time_control=g["time_control"],
                now=now,
                clock=g["clock"],
                commit=True,
                played=b["ply"] // 2 + 1,
            )
        )
        if t["expired"]:
            return "CLOCK_EXPIRED"
        r.setdefault("clocks", []).append(g["clock"])
        g["clock"] = t["clock"]
        r["deadline"] = t["deadline"]
    r["prior"] = x.pop("prior")
    g["board"] = board(
        x, b["moves_uci"] + [u], b["position_hashes"] + [x["position_hash"]]
    )
    g["move_telemetry"].append(
        dict(
            ply=b["ply"] + 1,
            uci=u,
            san=x["san"][-1],
            elapsed_ms=elapsed,
            server_received_at=now,
            is_engine=bool(
                g.get("players") and g["players"][side[color]]["type"] == "engine"
            ),
            eval_cp=None,
            engine_ns=x["engineNs"],
        )
    )
    if g["draw_offer"] and g["draw_offer"]["offered_by"] != color:
        g["draw_offer"] = None
    g["status"] = status(g)
    if x["status"] != "playing":
        why = dict(
            checkmate="checkmate",
            stalemate="stalemate",
            insufficient="insufficient_material",
            deadPosition="dead_position",
            fivefold="fivefold_repetition",
            seventyFive="seventy_five_move_rule",
        )[x["status"]]
        finish(r, now, why, side[turn] if why == "checkmate" else "draw")
    return None


def claim(r, q, now, color):
    g = r["state"]
    b = g["board"]
    if not g["started_at"]:
        return "GAME_NOT_ACTIVE", None
    if b["turn"] != color:
        return "OUT_OF_TURN", None
    if "ply" in q and (type(q["ply"]) != int or q["ply"] != b["ply"]):
        return "STALE_PLY", None
    intended = q.get("intended_uci")
    if "intended_uci" in q:
        if "ply" not in q:
            return "INVALID_ACTION", None
        if not isinstance(intended, str) or intended not in b["legal_moves"]:
            return "ILLEGAL_MOVE", None
        reasons = b["claim_moves"].get(intended, [])
    else:
        reasons = b["claimable"]
    if reasons:
        finish(
            r,
            now,
            "threefold_repetition" if "threefold" in reasons else "fifty_move_rule",
            "draw",
        )
        return "game.ended", None
    # Only an explicit, revision-bound claim has adverse effects. Do not
    # penalize a duplicated current-position claim twice on the same ply.
    if "ply" not in q or (not intended and r.get("penalized_ply") == b["ply"]):
        return "INVALID_ACTION", None
    penalty = 0
    if g["clock"]:
        t = rust(
            dict(
                time_control=g["time_control"],
                now=now,
                clock=g["clock"],
                incorrect_claim=True,
            )
        )
        penalty = t["penalty_ms"]
        g["clock"] = t["clock"]
    if g.get("mode", "free_play") != "free_play":
        g["draw_offer"] = dict(
            offered_by=color, offered_at_ply=b["ply"], expires_at=None
        )
        g["status"] = "DRAW_OFFERED"
    if intended:
        problem = advance(r, dict(uci=intended, ply=b["ply"]), now, color)
        if problem:
            return problem, None
        return ("game.ended" if g["status"] in terminal else "move.accepted"), penalty
    r["penalized_ply"] = b["ply"]
    return "sync.state", penalty


def action(r, q, now, color):
    g = r["state"]
    b = g["board"]
    a = q.get("action")
    offer = g["draw_offer"]
    if a == "abort" and b["ply"] < 2:
        finish(r, now, "abort")
    elif a == "close_analysis" and g.get("mode", "free_play") == "free_play":
        finish(r, now, "analysis_closed")
    elif not g["started_at"]:
        return "INVALID_ACTION"
    elif a == "resign":
        finish(r, now, "resignation", decisive_result(g, opposite[color]))
    elif a == "offer_draw" and not offer and g.get("mode", "free_play") != "free_play":
        g.update(
            draw_offer=dict(offered_by=color, offered_at_ply=b["ply"], expires_at=None),
            status="DRAW_OFFERED",
        )
        return "draw.offered"
    elif (
        offer and color != offer["offered_by"] and a in ["accept_draw", "decline_draw"]
    ):
        g["draw_offer"] = None
        if a == "accept_draw":
            if b["ply"] < 2:
                return "INVALID_ACTION"
            finish(r, now, "draw_agreement", "draw")
        else:
            g["status"] = status(g)
            return "draw.declined"
    elif (
        a == "takeback_request"
        and g.get("mode", "free_play") == "free_play"
        and (not g["clock"] or r.get("clocks"))
        and b["ply"]
    ):
        moves = b["moves_uci"][:-1]
        code, x = rust(dict(checkpoint=g["initial_fen"], moves=moves))
        if code != 200:
            return "UNAVAILABLE"
        r["prior"] = x.pop("prior")
        g["board"] = board(x, moves, b["position_hashes"][:-1])
        if g["clock"]:
            clock = r["clocks"].pop()
            clock["last_move_at"] = now
            t = rust(dict(time_control=g["time_control"], clock=clock, now=now))
            g["clock"] = t["clock"]
            r["deadline"] = t["deadline"]
        g.update(
            status="IN_PROGRESS",
            ended_at=None,
            draw_offer=None,
            result=dict(winner=None, reason=None),
        )
        g.pop("mate_evidence", None)
        g["move_telemetry"].pop()
        r.pop("penalized_ply", None)
        return "sync.state"
    else:
        return "INVALID_ACTION"
    return "game.ended"
