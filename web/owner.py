"""Minimal server-side client. Install pqcrypto==0.4.0 and requests."""

import base64
import json
import secrets
import time

import requests
from pqcrypto.sign import ml_dsa_44


def envelope(request, keys):
    public, secret = keys
    payload = json.dumps(
        dict(
            request=request,
            issued_at=time.time_ns() // 1_000_000,
            nonce=secrets.token_hex(16),
        ),
        separators=(",", ":"),
        allow_nan=False,
    )
    message = b"senchess.rules.owner.v2\n" + payload.encode("utf-8")
    signature = ml_dsa_44.sign(secret, message)
    return dict(
        protocol=2,
        public_key=base64.b64encode(public).decode(),
        signature=base64.b64encode(signature).decode(),
        payload=payload,
    )


def send(request, keys):
    response = requests.post(
        "https://engine.senchess.io/v1/play", json=envelope(request, keys), timeout=15
    )
    response.raise_for_status()
    return response.json()["game"]


if __name__ == "__main__":
    # Disposable example. Persist your own key pair securely before creating real games.
    keys = ml_dsa_44.generate_keypair()
    game = send(
        {"type": "game.create", "initial_fen": "2K5/7q/2k5/8/8/8/8/8 b - - 7 4"}, keys
    )
    for command in [
        {"type": "move.submit", "uci": "h7h8"},
        {"type": "game.undo"},
        {"type": "move.submit", "uci": "h7h8"},
        {"type": "game.finalize"},
    ]:
        game = send(
            dict(command, game_id=game["game_id"], revision=game["revision"]), keys
        )
        print(
            game["revision"], game["status"], game["board"]["moves_san"], game["result"]
        )


def rotate(game, replacement):
    """Sign this request with the current key using send()."""
    public, secret = replacement
    gid, revision = game["game_id"], game["revision"]
    message = f"senchess.rules.rotate.v1\n{game['owner_id']}\n{gid}\n{revision}"
    return dict(
        type="owner.rotate",
        game_id=gid,
        revision=revision,
        public_key=base64.b64encode(public).decode(),
        signature=base64.b64encode(ml_dsa_44.sign(secret, message.encode())).decode(),
    )
