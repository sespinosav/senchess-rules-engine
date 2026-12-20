"""Opt-in end-to-end checks on disposable signed games. No private data in output."""

import concurrent.futures
import secrets
import time
from ownership import signed, key, ml_dsa_44
from owner import rotate


def write(g, kind, keys=key, **fields):
    return signed(
        dict(type=kind, game_id=g["game_id"], revision=g["revision"], **fields),
        keys=keys,
    )["game"]


def sync(g, keys=key):
    return signed(dict(type="sync.request", game_id=g["game_id"]), keys=keys)["game"]


cmd = dict(type="game.create", idempotency_key=secrets.token_hex(16))
g = signed(cmd)["game"]
assert g["created_at"] == g["updated_at"]
assert signed(cmd)["game"] == g
g = write(g, "move.submit", uci="e2e4")
assert g["updated_at"] >= g["created_at"]
assert signed(cmd)["game"] == g
replacement = ml_dsa_44.generate_keypair()
g = signed(rotate(g, replacement))["game"]
assert sync(g, replacement) == g
g = write(g, "move.submit", replacement, uci="e7e5")
g = write(g, "draw.agree", replacement)
assert g["result"] == dict(reason="draw_agreement", winner="draw")
g = write(g, "game.undo", replacement)
assert g["board"]["moves_uci"] == ["e2e4"]
g = write(g, "game.resign", replacement, side="white")
assert g["result"]["winner"] == "black" and "mate_evidence" in g
g = write(g, "game.finalize", replacement)
assert g["finalized"] and sync(g, replacement) == g
print(
    "Idempotency, timestamps, key replacement, agreement, undo and resignation passed"
)
g = signed(dict(type="game.create"))["game"]
g = write(g, "move.submit", uci="d2d4")


def race(kind):
    q = dict(type=kind, game_id=g["game_id"], revision=1)
    if kind == "move.submit":
        q["uci"] = "d7d5"
    from ownership import envelope, URL, requests

    r = requests.post(URL, json=envelope(q, key), timeout=15)
    assert r.status_code in (200, 409)
    return r.status_code


with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    assert sorted(pool.map(race, ["game.undo", "game.finalize", "move.submit"])) == [
        200,
        409,
        409,
    ]
g = sync(g)
assert g["revision"] == 2
if not g["finalized"]:
    write(g, "game.finalize")
print("Three competing writes produced exactly one successor")
g = signed(
    dict(
        type="game.create",
        time_control=dict(type="sudden_death", white_config=dict(initial_ms=1000)),
    )
)["game"]
time.sleep(1.1)
g = sync(g)
assert g["result"]["reason"] == "timeout" and not g["finalized"]
write(g, "game.finalize")
g = signed(dict(type="game.create"))["game"]
g = write(g, "game.cancel")
assert not g["finalized"] and g["result"]["winner"] is None
write(g, "game.finalize")
print("Deadline, review, cancellation and permanent lock passed")
