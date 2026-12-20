"""Offline integration checks for the exact Lambda handlers, Lua and native verifier."""

import base64
import json
import os
import secrets
import sys
from pathlib import Path
from unittest.mock import patch

import fakeredis
from jsonschema import Draft202012Validator

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "web"), str(root / "rooms")]
from owner import envelope, ml_dsa_44

spec = json.loads((root / "docs/protocol.schema.json").read_text())


def validate(data, name):
    assert Draft202012Validator({**spec, "$ref": "#/$defs/" + name}).is_valid(
        data
    ), name


os.chdir(root / "rooms")
os.environ.update(
    REFEREE=str(root / "target/release/referee"),
    CACHE="localhost",
    SOCKET="https://localhost",
    AWS_DEFAULT_REGION="us-east-1",
    AWS_EC2_METADATA_DISABLED="true",
)
import hot, proof, edge, sessions
from owner import rotate

hot.db = fakeredis.FakeRedis(decode_responses=True)
hot.read, hot.store, hot.limit = [
    hot.db.register_script(Path(n + ".lua").read_text())
    for n in ("read", "store", "limit")
]
edge.invoke = lambda e: hot.handler(e, None)
records = {}


def put(**q):
    row = q["Item"]
    key = row["pk"]["S"]
    prev = records.get(key)
    cond = q.get("ExpressionAttributeValues")
    if (not cond and prev) or (
        cond
        and (
            not prev
            or prev["revision"] != cond[":v"]
            or prev["holder"] != cond[":owner"]
            or prev["locked"] != cond[":open"]
        )
    ):
        raise edge.ddb.exceptions.ConditionalCheckFailedException({}, "PutItem")
    records[key] = row


sessions.client = lambda: edge.ddb
edge.ddb.put_item = put
edge.ddb.get_item = lambda **q: {"Item": records.get(q["Key"]["pk"]["S"])}
edge.send = lambda *_: None
seed = base64.b64encode(secrets.token_bytes(32)).decode()
proof.seed = lambda: seed
os.environ["BOARD_OWNER"] = proof.fingerprint(proof.sign_board({})["public_key"])
keys = ml_dsa_44.generate_keypair()
second = ml_dsa_44.generate_keypair()


def call(q, status=200, ws=False):
    ctx = (
        {"connectionId": "synthetic", "identity": {"sourceIp": "loopback"}}
        if ws
        else {"http": {"sourceIp": "loopback"}}
    )
    r = edge.handler(dict(requestContext=ctx, body=json.dumps(q)), None)
    x = json.loads(r["body"])
    assert r["statusCode"] == status, (r["statusCode"], x.get("code"))
    validate(x, "Response")
    return x


def request(q, keys=keys):
    env = envelope(q, keys)
    validate(env, "Ingress")
    validate(json.loads(env["payload"]), "OwnerPayload")
    return env


env = request({"type": "game.create"})
g = call(env)["game"]
gid = g["game_id"]
sync = dict(type="sync.request", game_id=gid)
assert call(env, 409)["code"] == "REPLAY"
with patch("owner.time.time_ns", return_value=0):
    assert call(request(sync), 403)["code"] == "UNAUTHORIZED_OWNER"
assert call(request(sync, second), ws=True)["code"] == "UNAUTHORIZED_OWNER"
assert call(dict(request(sync), payload="{}"), 403)["code"] == "UNAUTHORIZED_OWNER"
assert call(dict(protocol=1, proof="sign"), 400)["code"] == "BAD_REQUEST"
assert (
    call(dict(protocol=1, type="sync.request", game_id=gid), 403)["code"]
    == "UNAUTHORIZED_ACTOR"
)
for name in ["game.undo", "game.finalize", "move.submit", "draw.claim"]:
    req = dict(type=name, game_id=gid, revision=0)
    if name == "move.submit":
        req.update(uci="e2e4")
    bad = call(request(req, second), 403)
    assert bad["code"] == "UNAUTHORIZED_OWNER" and not bad.get("sync_fen")
assert call(request(sync), ws=True)["game"] == g
end = call(request(dict(type="game.finalize", game_id=gid, revision=0)))["game"]
assert end["finalized"] and len(records) == 1
hot.db.flushall()
assert call(request(sync))["game"] == end
assert call(request(sync, second), 403)["code"] == "UNAUTHORIZED_OWNER"
assert (
    call(request(dict(type="game.undo", game_id=gid, revision=1)), 409)["code"]
    == "GAME_ALREADY_FINISHED"
)
keyed = dict(type="game.create", idempotency_key=secrets.token_hex(16))
g = call(request(keyed))["game"]
assert call(request(keyed))["game"] == g
assert (
    call(request(dict(keyed, time_control=None)), 409)["code"] == "IDEMPOTENCY_CONFLICT"
)
transfer = rotate(g, second)
assert (
    call(request(dict(transfer, signature=env["signature"])), 403)["code"]
    == "UNAUTHORIZED_OWNER"
)
g = call(request(transfer))["game"]
assert g["revision"] == 1 and g["owner_id"] == proof.fingerprint(transfer["public_key"])
assert call(request(keyed), 403)["code"] == "UNAUTHORIZED_OWNER"
assert (
    call(request(dict(sync, game_id=g["game_id"])), 403)["code"] == "UNAUTHORIZED_OWNER"
)


def step(g, kind, **fields):
    return call(
        request(
            dict(type=kind, game_id=g["game_id"], revision=g["revision"], **fields),
            second,
        )
    )["game"]


g = step(g, "move.submit", uci="e2e4")
g = step(g, "move.submit", uci="e7e5")
stale = sessions.read(g["game_id"], g["updated_at"])
g = step(g, "draw.agree")
assert g["result"]["winner"] == "draw"
assert not sessions.write(stale, 3, g["owner_id"], g["updated_at"])
g = step(g, "game.undo")
assert g["board"]["moves_uci"] == ["e2e4"]
g = step(g, "game.resign", side="white")
assert g["result"]["winner"] == "black"
g = step(g, "game.finalize")
assert g["finalized"]
assert not sessions.write(stale, g["revision"], g["owner_id"], g["updated_at"])
g = step(call(request(dict(type="game.create"), second))["game"], "game.cancel")
assert g["status"] == "REVIEW" and g["result"]["reason"] == "abort"
hot.db.flushall()
for choice in ("white", "black", "random"):
    r = call(dict(protocol=1, type="game.create", mode="pvp", creator_color=choice))
    g = r["game"]
    c = g["creator_color"]
    assert c in ("white", "black") and choice in (c, "random")
    assert g["players"][c]["actor_id"] == r["actor_id"]
    b = call(
        dict(protocol=1, type="game.join", game_id=g["game_id"], invite=r["invite"])
    )
    assert (
        b["game"]["players"]["black" if c == "white" else "white"]["actor_id"]
        == b["actor_id"]
    )
assert hot.limit(keys=["test"], args=[1, 1]) == "OK"
assert hot.limit(keys=["test"], args=[1, 1]) == "RATE_LIMITED"
print(
    "Offline owner binding, schema, expiry, replay, archive recovery, WS, seat colors and rate limits passed"
)
