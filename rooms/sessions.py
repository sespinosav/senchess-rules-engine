"""Durable owner snapshots. Keep the revision, owner and finality in the write condition."""

import json
import zlib
import secrets
from functools import lru_cache
import boto3

TABLE = "senchess-sessions"
CHUNK = 350_000


@lru_cache(maxsize=1)
def client():
    return boto3.client("dynamodb")


def get(key):
    return (
        client()
        .get_item(TableName=TABLE, Key={"pk": {"S": key}}, ConsistentRead=True)
        .get("Item")
    )


def read(gid, now):
    row = get(gid)
    if not row or ("expires" in row and int(row["expires"]["N"]) * 1000 <= now):
        return None
    data = row["snapshot"]["B"]
    if "parts" in row:
        data += b"".join(get(part["S"])["snapshot"]["B"] for part in row["parts"]["L"])
    return json.loads(zlib.decompress(data))


def write(r, previous, owner, now):
    g = r["state"]
    gid = g["game_id"]
    ttl = (
        {}
        if g["finalized"]
        else {
            "expires": {
                "N": str(
                    max(now // 1000 + 604800, (r["deadline"] or now) // 1000 + 86400)
                )
            }
        }
    )
    data = zlib.compress(json.dumps(r, separators=(",", ":")).encode(), 1)
    row = dict(
        pk={"S": gid},
        snapshot={"B": data[:CHUNK]},
        revision={"N": str(g["revision"])},
        holder={"S": g["owner_id"]},
        locked={"BOOL": g["finalized"]},
        **ttl,
    )
    put = dict(
        TableName=TABLE, Item=row, ConditionExpression="attribute_not_exists(pk)"
    )
    if previous is not None:
        put.update(
            ConditionExpression="#revision = :v AND #holder = :owner AND #locked = :open",
            ExpressionAttributeNames={
                "#revision": "revision",
                "#holder": "holder",
                "#locked": "locked",
            },
            ExpressionAttributeValues={
                ":v": {"N": str(previous)},
                ":owner": {"S": owner},
                ":open": {"BOOL": False},
            },
        )
    db = client()
    try:
        if len(data) <= CHUNK:
            db.put_item(**put)
        else:
            # Atomic publication. Unique part IDs keep an in-flight old read consistent.
            parts = []
            row["parts"] = {"L": []}
            for start in range(CHUNK, len(data), CHUNK):
                pk = {"S": gid + "#" + secrets.token_hex(16)}
                row["parts"]["L"].append(pk)
                parts.append(
                    dict(
                        Put=dict(
                            TableName=TABLE,
                            Item=dict(
                                pk=pk,
                                snapshot={"B": data[start : start + CHUNK]},
                                **ttl,
                            ),
                            ConditionExpression="attribute_not_exists(pk)",
                        )
                    )
                )
            db.transact_write_items(TransactItems=[dict(Put=put), *parts])
    except db.exceptions.ConditionalCheckFailedException:
        return False
    except db.exceptions.TransactionCanceledException as e:
        if (
            e.response.get("CancellationReasons", [{}])[0].get("Code")
            != "ConditionalCheckFailed"
        ):
            raise
        return False
    return True
