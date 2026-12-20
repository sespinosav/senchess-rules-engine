"""Signed consumer operations. No player credentials or seat policy on this path."""

import json
import re, hashlib, uuid
import sessions, proof
from game import (
    action,
    advance,
    claim,
    create,
    finish,
    eq,
    error,
    expire,
    finalize,
    uid,
)

FIELDS = {
    "game.create": {"initial_fen", "time_control", "idempotency_key"},
    "sync.request": {"game_id"},
    "move.submit": {"game_id", "revision", "uci"},
    "game.undo": {"game_id", "revision"},
    "draw.claim": {"game_id", "revision", "intended_uci"},
    "game.resign": {"game_id", "revision", "side"},
    "draw.agree": {"game_id", "revision"},
    "game.cancel": {"game_id", "revision"},
    "owner.rotate": {"game_id", "revision", "public_key", "signature"},
    "game.finalize": {"game_id", "revision"},
}


def dispatch(owner, q, now):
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
    digest = None
    if creating and "idempotency_key" in q:
        key = q["idempotency_key"]
        if not isinstance(key, str) or not re.fullmatch("[a-zA-Z0-9_-]{16,96}", key):
            return error("BAD_REQUEST")
        raw = hashlib.sha256((owner + "." + key).encode()).digest()[:16]
        gid = "og_" + str(uuid.UUID(bytes=raw, version=4))
        digest = hashlib.sha256(
            json.dumps(q, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    for _ in range(4):
        r = sessions.read(gid, now)
        penalty = None
        previous = None
        if creating:
            if r:
                if not digest or not eq(owner, r["state"]["owner_id"]):
                    return error("UNAUTHORIZED_OWNER")
                if not eq(digest, r.get("creation")):
                    return error("IDEMPOTENCY_CONFLICT")
                return dict(
                    body=dict(type="game.created", game=r["state"], server_time=now)
                )
            r, issue = create(json.loads(json.dumps(q)), now, None)
            if issue:
                return error(issue)
            g = r["state"]
            g.update(game_id=gid, owner_id=owner)
            r["creation"] = digest
            msg = "game.created"
        else:
            if not r:
                return error("UNAUTHORIZED_OWNER")
            now = max(now, r["state"]["updated_at"])
            previous = r["state"]["revision"]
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
            elif kind == "owner.rotate":
                replacement = proof.rotation(owner, gid, previous, q)
                if not replacement or eq(owner, replacement):
                    return error("UNAUTHORIZED_OWNER")
                g["owner_id"] = replacement
                msg = "owner.rotated"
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
                if kind == "game.resign":
                    if q.get("side") not in ("white", "black"):
                        return error("BAD_REQUEST")
                    msg = action(r, dict(action="resign"), now, q["side"][0])
                elif kind == "draw.agree":
                    if b["ply"] < 2:
                        return error("INVALID_ACTION")
                    finish(r, now, "draw_agreement", "draw")
                    msg = "game.ended"
                elif kind == "game.cancel":
                    finish(r, now, "abort")
                    msg = "game.ended"
                elif kind == "draw.claim":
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
        if not sessions.write(r, previous, owner, now):
            continue
        body = dict(type=msg, game=g, server_time=now)
        if penalty is not None:
            body.update(claim_rejected=True, penalty_ms=penalty)
        return dict(body=body)
    return error("STALE_REVISION")
