"""Signed consumer operations. No player credentials or seat policy on this path."""

import json
import re
from game import (
    action,
    advance,
    claim,
    create,
    encode,
    eq,
    error,
    expire,
    finalize,
    uid,
)

FIELDS = {
    "game.create": {"initial_fen", "time_control"},
    "sync.request": {"game_id"},
    "move.submit": {"game_id", "revision", "uci"},
    "game.undo": {"game_id", "revision"},
    "draw.claim": {"game_id", "revision", "intended_uci"},
    "game.finalize": {"game_id", "revision"},
}


def retry(gid, read):
    _, raw = read(keys=["game:" + gid])
    if raw:
        g = json.loads(raw)["state"]
        if g["finalized"]:
            return {"archive": g}
    return {}


def dispatch(owner, q, read, store):
    kind = q.get("type")
    if (
        not isinstance(kind, str)
        or kind not in FIELDS
        or set(q) - FIELDS[kind] - {"type"}
    ):
        return error("BAD_REQUEST")
    creating = kind == "game.create"
    gid = uid("og") if creating else q.get("game_id")
    if not isinstance(gid, str) or not re.fullmatch("og_[a-f0-9-]{36}", gid):
        return error("UNAUTHORIZED_OWNER")
    key = "game:" + gid
    for _ in range(4):
        now, old = read(keys=[key])
        penalty = None
        if creating:
            if old:
                return error("UNAVAILABLE")
            r, issue = create(q, now, None)
            if issue:
                return error(issue)
            g = r["state"]
            g.update(game_id=gid, owner_id=owner)
            msg = "game.created"
        else:
            if not old:
                # The edge can only fetch the partition for this verified key.
                return dict(lookup=[owner, gid, kind, now])
            r = json.loads(old)
            g = r["state"]
            if not eq(g["owner_id"], owner):
                return error("UNAUTHORIZED_OWNER")
            sync = kind == "sync.request"
            if g["finalized"]:
                if not sync:
                    return error("GAME_ALREADY_FINISHED")
                return dict(body=dict(type="sync.state", game=g, server_time=now))
            if not sync and (
                type(q.get("revision")) is not int or q["revision"] != g["revision"]
            ):
                return error("STALE_REVISION")
            # Settle on the first authenticated observation after a clock flag.
            flagged = (
                r["deadline"] is not None and now >= r["deadline"] and expire(r, now)
            )
            if flagged:
                msg = "game.ended"
            elif sync:
                return dict(body=dict(type="sync.state", game=g, server_time=now))
            elif kind == "game.finalize":
                finalize(r, now)
                msg = "game.finalized"
            elif kind == "game.undo":
                msg = action(
                    r, dict(action="takeback_request"), now, g["board"]["turn"]
                )
            elif g["status"] == "REVIEW":
                return error("GAME_IN_REVIEW")
            else:
                b = g["board"]
                if kind == "draw.claim":
                    msg, penalty = claim(r, dict(q, ply=b["ply"]), now, b["turn"])
                else:
                    issue = advance(r, dict(q, ply=b["ply"]), now, b["turn"])
                    if issue:
                        return error(issue)
                    msg = "game.ended" if g["status"] == "REVIEW" else "move.accepted"
            if "." not in msg:
                return error(msg)
            g["revision"] += 1
            g["updated_at"] = now
        state = "closed" if g["finalized"] else "owned"
        # Preserve long time controls beyond the ordinary idle retention window.
        ttl = max(604800, ((r["deadline"] or now) - now) // 1000 + 86400)
        if not store(keys=[key], args=[old, encode(r), gid, state, now, "", ttl]):
            continue
        body = dict(type=msg, game=g, server_time=now)
        if penalty is not None:
            body.update(claim_rejected=True, penalty_ms=penalty)
        packet = dict(body=body)
        if g["finalized"]:
            packet["archive"] = g
        return packet
    return error("STALE_REVISION")
