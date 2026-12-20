"""Private room coordinator. All client inputs arrive through the public adapter."""

import json, os, re
from pathlib import Path
import redis
from engine import rust

from game import (
    action,
    advance,
    begin,
    claim,
    create,
    encode,
    eq,
    error,
    expire,
    finalize,
    finish,
    opposite,
    player,
    side,
    terminal,
    token,
    uid,
    valid_actor,
)
import proof, owned

db = redis.Redis(
    host=os.environ["CACHE"],
    ssl=True,
    decode_responses=True,
    socket_timeout=3,
    socket_connect_timeout=3,
)
read, store = [
    db.register_script(Path(name + ".lua").read_text()) for name in ["read", "store"]
]
limit = db.register_script(Path("limit.lua").read_text())


def authorize(event):
    code = limit(keys=["ip:" + event["source"]], args=[12, 32])
    if code != "OK":
        return error(code)
    board = event.get("sandbox") is True
    auth = proof.verify(event["envelope"], board)
    if not auth:
        return error("UNAUTHORIZED_OWNER")
    owner, signed = auth
    if board != eq(owner, os.environ["BOARD_OWNER"]):
        return error("UNAUTHORIZED_OWNER")
    code = limit(
        keys=["rate:" + owner, "nonce:" + owner + ":" + signed["nonce"]],
        args=[25 if board else 10, 60 if board else 24, signed["issued_at"]],
    )
    if code != "OK":
        return error(code)
    q = signed["request"]
    if q.get("type") == "game.create":
        # Creation reserves memory for a new room. Limit separately from moves.
        if limit(keys=["create:" + event["source"]], args=[1, 12]) != "OK":
            return error("RATE_LIMITED")
    if not board:
        now, _ = read(keys=["clock"])
        return owned.dispatch(owner, q, now)
    return sandbox(q, event.get("cid", ""), False, owner)


def handler(event, context):
    # IAM-only event. The public adapter can only forward a nested request.
    if "enroll" in event:
        actor = event["enroll"]
        if not valid_actor(actor) or not actor.startswith(("usr_", "bot_")):
            return {"code": "UNAUTHORIZED_ACTOR"}
        secret = token()
        if not db.set("actor:" + actor, secret, nx=True):
            return {"code": "ALREADY_ENROLLED"}
        return dict(actor_id=actor, token=secret)
    if "ack" in event:
        gid = event["ack"]
        with db.pipeline() as p:
            p.zrem("pending_archive", gid).expire("game:" + gid, 86400).execute()
        return {}
    if "scan" in event:
        now, _ = read(keys=["scan"])
        return list(
            dict.fromkeys(
                db.zrangebyscore("game_timeouts", 0, now, start=0, num=32)
                + db.zrangebyscore("pending_archive", 0, now, start=0, num=32)
            )
        )
    if event.get("connect"):
        return {}
    if "envelope" in event:
        return authorize(event)
    q = event["request"]
    kind = q.get("type")
    cid = event.get("cid", "")
    internal = event.get("internal") == "timer" and kind == "tick"
    if internal and q["game_id"].startswith("og_"):
        return {}
    if kind != "disconnect" and not internal:
        return error("UNAUTHORIZED_OWNER")
    return sandbox(q, cid, internal, os.environ["BOARD_OWNER"])


def sandbox(q, cid, internal, owner):
    kind = q["type"]
    if kind == "disconnect":
        binding = db.get("ws:" + cid)
        if not binding:
            return {}
        gid, actor = binding.split("|")
    else:
        gid = q.get("game_id")
        actor = q.get("actor_id")
        if kind in ("game.create", "game.join") and actor is None:
            actor = uid("gst")
        if not internal and not valid_actor(actor):
            return error("UNAUTHORIZED_ACTOR")
        if kind != "game.create" and (
            not isinstance(gid, str) or not re.fullmatch("gm_[0-9a-f-]{36}", gid)
        ):
            return error("GAME_NOT_ACTIVE")
    if kind == "game.create":
        gid = uid("gm")
    key = "game:" + gid
    issued = None
    if not internal and kind != "disconnect":
        auth = "actor:" + actor
        secret = db.get(auth)
        if (
            not secret
            and kind in ["game.create", "game.join"]
            and "actor_id" not in q
            and actor.startswith("gst_")
        ):
            issued = token()
            if not db.set(auth, issued, nx=True, ex=366 * 86400):
                return error("UNAUTHORIZED_ACTOR")
        elif not eq(secret, q.get("token")):
            return error("UNAUTHORIZED_ACTOR")
        elif actor.startswith("gst_"):
            db.expire(auth, 366 * 86400)
    for _ in range(5):
        now, old = read(keys=[key])
        msg = "sync.state"
        penalty = None
        extra = {}
        rej = None
        if kind == "game.create":
            if old:
                return error("UNAVAILABLE")
            r, problem = create(q, now, actor)
            if problem:
                if issued:
                    db.delete(auth)
                return error(problem, now=now)
            g = r["state"]
            g["game_id"] = gid
            r["owner"] = owner
            msg = "game.created"
            if r["invite"]:
                extra["invite"] = r["invite"]
            color = g["creator_color"][0]
        else:
            if not old:
                if issued:
                    db.delete(auth)
                return error("GAME_NOT_ACTIVE", now=now)
            r = json.loads(old)
            if not eq(r.get("owner", owner), owner):
                return error("UNAUTHORIZED_OWNER")
            r["owner"] = owner
            g = r["state"]
            g.setdefault("revision", 0)
            g.setdefault("creator_color", "white")
            g.setdefault("finalized", g["status"] in {"FINISHED", "ABORTED"})
            g.setdefault("finalized_at", g["ended_at"] if g["finalized"] else None)
            guest = opposite[g["creator_color"][0]]
            b = g["board"]
            color = next(
                (
                    k
                    for k in side
                    if actor and g["players"][side[k]]["actor_id"] == actor
                ),
                None,
            )
            if kind == "game.join":
                if (
                    g["mode"] == "free_play"
                    or g["players"][side[guest]]["actor_id"] is not None
                ):
                    if issued:
                        db.delete(auth)
                    return error("ROOM_FULL")
                if (
                    color
                    or not eq(r["invite"], q.get("invite"))
                    or r["expected"] not in (None, actor)
                ):
                    if issued:
                        db.delete(auth)
                    return error("UNAUTHORIZED_ACTOR")
            elif not color and not internal:
                return error("UNAUTHORIZED_ACTOR")
            if g["mode"] == "free_play":
                color = b["turn"]
            if g["finalized"]:
                if kind not in ["sync.request", "tick", "disconnect"]:
                    return error("GAME_ALREADY_FINISHED", g, now)
                if kind == "disconnect":
                    return {}
                return dict(
                    body=dict(type="sync.state", game=g, server_time=now),
                    archive=g if kind == "tick" else None,
                )
            if (
                kind in ("game.finalize", "game.action", "move.submit")
                and ("revision" in q or kind == "game.finalize")
                and (
                    type(q.get("revision")) is not int or q["revision"] != g["revision"]
                )
            ):
                return error("STALE_REVISION", g, now)
            if "status" not in b:
                code, state = rust(
                    dict(protocol=1, fen=g["initial_fen"], moves=b["moves_uci"])
                )
                if code != 200:
                    return error("GAME_NOT_ACTIVE", g, now)
                b["claim_moves"] = state["claim_moves"]
                b.update(
                    status=state["status"], is_checkmate=state["status"] == "checkmate"
                )
                if state["status"] == "deadPosition":
                    finish(r, now, "dead_position", "draw")
            changed = expire(r, now)
            if kind == "game.finalize":
                if g["mode"] != "free_play" and (
                    g["status"] != "REVIEW"
                    or g["players"][g["creator_color"]]["actor_id"] != actor
                ):
                    return error("INVALID_ACTION", g, now)
                finalize(r, now)
                msg = "game.finalized"
            elif kind == "game.action" and q.get("action") == "takeback_request":
                if (
                    type(q.get("revision")) is not int
                    or "intended_uci" in q
                    or "ply" in q
                ):
                    return error("STALE_REVISION", g, now)
                msg = action(r, q, now, color)
                if msg != "sync.state":
                    return error(msg, g, now)
            elif g["status"] in terminal:
                if not changed:
                    if kind in ("tick", "disconnect"):
                        return {}
                    if kind != "sync.request":
                        return error("GAME_IN_REVIEW", g, now)
                    return dict(body=dict(type="sync.state", game=g, server_time=now))
                msg = "game.ended"
                if kind == "move.submit":
                    rej = (
                        "CLOCK_EXPIRED"
                        if g["result"]["reason"] == "timeout"
                        else "GAME_ALREADY_FINISHED"
                    )
            elif kind == "game.join":
                g["players"][side[guest]] = player(actor)
                color = guest
                r["invite"] = None
                begin(r, now)
                msg = "game.started"
            elif kind == "disconnect":
                if r["peers"].get(actor) != cid:
                    return {}
                del r["peers"][actor]
                for name, p in g["players"].items():
                    if p["actor_id"] == actor:
                        p["connected"] = False
                if (
                    g["mode"] != "free_play"
                    and g["started_at"]
                    and g["time_control"]["type"] != "correspondence"
                ):
                    r["offline"][color] = now + 90000
            elif kind == "tick":
                if not changed:
                    return {}
            elif kind == "game.action":
                if q.get("action") == "claim_draw":
                    msg, penalty = claim(r, q, now, color)
                elif "intended_uci" in q or "ply" in q:
                    msg = "INVALID_ACTION"
                else:
                    msg = action(r, q, now, color)
                if "." not in msg:
                    return error(msg, g, now)
            elif kind == "move.submit":
                if not g["started_at"]:
                    return error("GAME_NOT_ACTIVE", g, now)
                issue = advance(r, q, now, color)
                if issue:
                    return error(issue, g, now)
                msg = "game.ended" if g["status"] in terminal else "move.accepted"
            elif kind != "sync.request":
                return error("INVALID_ACTION", g, now)
        if issued:
            extra.update(actor_id=actor, token=issued)
        if cid and kind != "disconnect":
            r["peers"][actor] = cid
        if kind not in ("disconnect", "tick") and color:
            r["offline"].pop(color, None)
            for p in g["players"].values():
                if p["actor_id"] == actor:
                    p["connected"] = True
        if kind not in ["tick", "disconnect"]:
            r["idle"] = now + 86400000
        if kind not in ("game.create", "sync.request", "disconnect") or (
            kind == "sync.request" and changed
        ):
            g["revision"] += 1
        g["updated_at"] = now
        closed = g["status"] in terminal
        due = [r["deadline"] or r["idle"], *r["offline"].values()]
        if g["draw_offer"] and g["draw_offer"]["expires_at"] is not None:
            due.append(g["draw_offer"]["expires_at"])
        next_at = ("closed" if g["finalized"] else "review") if closed else min(due)
        if not store(
            keys=[key, "ws:" + cid],
            args=[
                old,
                encode(r),
                gid,
                next_at,
                now,
                gid + "|" + actor if cid and kind != "disconnect" else "",
            ],
        ):
            continue
        body = dict(type=msg, game=g, server_time=now)
        if penalty is not None:
            body.update(claim_rejected=True, penalty_ms=penalty)
        if msg == "move.accepted" or (
            msg == "game.ended"
            and (kind == "move.submit" or penalty is not None)
            and not rej
        ):
            b = g["board"]
            body.update(
                san=b["moves_san"][-1],
                clock=g["clock"],
                **{
                    k: b[k]
                    for k in [
                        "fen",
                        "ply",
                        "in_check",
                        "checked_king_square",
                        "legal_moves",
                    ]
                }
            )
        packet = dict(
            body=body,
            private=extra,
            targets=(
                [v for v in r["peers"].values() if v != cid]
                if kind != "sync.request" or closed
                else []
            ),
        )
        if rej:
            packet["rejection"] = error(rej, g, now)["body"]
        if g["finalized"]:
            packet["archive"] = g
        elif kind != "sync.request" or msg != "sync.state":
            if r["deadline"] and (
                kind in ["game.create", "game.join", "move.submit"]
                or q.get("action") == "takeback_request"
                or msg == "move.accepted"
            ):
                packet["timer"] = dict(game_id=gid, due=r["deadline"], now=now)
        return packet
    return error("STALE_PLY")
