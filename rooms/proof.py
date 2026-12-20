"""Two domains. Only the website consumer has a signing key on this service."""

import base64
import hashlib
import json
import re
import secrets
import time
from functools import lru_cache

from engine import rust

PARAMETER = "/senchess/board/ml-dsa-44"
OWNER = "senchess.rules.owner.v2\n"
BOARD = "senchess.board.v1\n"


def unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("duplicate field")
    return out


def parse(raw):
    def invalid(_):
        raise ValueError("non-finite number")

    data = json.loads(raw, object_pairs_hook=unique, parse_constant=invalid)
    # Reject unpaired surrogates and overflowed floats before crossing into Rust.
    json.dumps(data, ensure_ascii=False, allow_nan=False).encode("utf8")
    return data


@lru_cache(maxsize=1)
def seed():
    import boto3

    return boto3.client("ssm").get_parameter(Name=PARAMETER, WithDecryption=True)[
        "Parameter"
    ]["Value"]


def sign_board(request):
    payload = json.dumps(
        dict(
            request=request,
            issued_at=int(time.time() * 1000),
            nonce=secrets.token_hex(16),
        ),
        separators=(",", ":"),
        allow_nan=False,
    )
    msg = dict(proof="sign", message=BOARD + payload)
    proof = rust(msg) or rust(dict(**msg, seed=seed()))
    return dict(payload=payload, **proof)


def fingerprint(pk):
    return hashlib.sha256(base64.b64decode(pk, validate=True)).hexdigest()


def verify(envelope, board):
    try:
        pk, sig, raw = [envelope[k] for k in ("public_key", "signature", "payload")]
        if (
            not all(isinstance(x, str) for x in (raw, pk, sig))
            or len(pk) != 1752
            or len(sig) != 3228
        ):
            return
        if not rust(
            dict(
                proof="verify",
                message=(BOARD if board else OWNER) + raw,
                signature=sig,
                public_key=pk,
            )
        ):
            return
        signed = parse(raw)
        if (
            not isinstance(signed, dict)
            or set(signed) != {"request", "nonce", "issued_at"}
            or not isinstance(signed["request"], dict)
            or type(signed["issued_at"]) is not int
            or not 0 <= signed["issued_at"] < 2**53
            or not isinstance(signed["nonce"], str)
            or not re.fullmatch("[a-f0-9]{32}", signed["nonce"])
        ):
            return
        return fingerprint(pk), signed
    except (ValueError, KeyError, RecursionError, TypeError):
        return

def rotation(owner,gid,revision,q):
    """A second ML-DSA proof confirms possession of the destination key."""
    pk,sig=q.get("public_key"),q.get("signature")
    if not isinstance(pk,str) or not isinstance(sig,str) or len(pk)!=1752 or len(sig)!=3228: return
    message=f"senchess.rules.rotate.v1\n{owner}\n{gid}\n{revision}"
    if rust(dict(proof="verify",message=message,signature=sig,public_key=pk)):
        return fingerprint(pk)
