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
import hot, proof, edge

hot.db = fakeredis.FakeRedis(decode_responses=True)
hot.read, hot.store, hot.limit = [
    hot.db.register_script(Path(n + ".lua").read_text())
    for n in ("read", "store", "limit")
]
edge.invoke = lambda e: hot.handler(e, None)
records = {}
edge.ddb.put_item = lambda **q: records.setdefault(q["Item"]["pk"]["S"], q["Item"])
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
hot.db.delete("game:" + gid)
assert call(request(sync))["game"] == end
assert call(request(sync, second), 403)["code"] == "UNAUTHORIZED_OWNER"
assert (
    call(request(dict(type="game.undo", game_id=gid, revision=1)), 409)["code"]
    == "GAME_ALREADY_FINISHED"
)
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
