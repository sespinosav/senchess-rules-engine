"""Non-VPC transport, delivery and archive. Never trust client-supplied internal events."""

import boto3, json, os, base64, math, hashlib
import proof
from boto3.dynamodb.types import TypeSerializer, TypeDeserializer
from botocore.exceptions import ClientError
from engine import rust

client = boto3.client("lambda")
sqs = boto3.client("sqs")
ddb = boto3.client("dynamodb")
socket = boto3.client("apigatewaymanagementapi", endpoint_url=os.environ["SOCKET"])
table = "senchess-history"


def wire(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def invoke(event):
    r = client.invoke(FunctionName="senchess-referee", Payload=wire(event))
    if "FunctionError" in r:
        raise RuntimeError("referee unavailable")
    return json.load(r["Payload"])


def item(row):
    return {k: TypeSerializer().serialize(v) for k, v in row.items()}


def archive(g):
    pk = g["game_id"]

    def put(row):
        return {
            "Put": dict(
                TableName=table,
                Item=item(row),
                ConditionExpression="attribute_not_exists(pk)",
            )
        }

    if "owner_id" in g:
        archive_id = g["owner_id"] + "#" + pk
        try:
            ddb.put_item(
                TableName=table,
                Item=item(dict(pk=archive_id, kind="owned", game=g)),
                ConditionExpression="attribute_not_exists(pk)",
            )
        except ddb.exceptions.ConditionalCheckFailedException:
            pass
        invoke({"ack": pk})
        return
    writes = [put(dict(pk=pk, kind="game", game=g))]
    actors = set()
    for s, p in g["players"].items():
        a = p["actor_id"]
        if a and a not in actors:
            actors.add(a)
            writes.append(
                put(
                    dict(
                        pk=pk + "#" + s,
                        kind="history",
                        actor_id=a,
                        game_id=pk,
                        ended_at=g["ended_at"],
                        mode=g["mode"],
                        result=g["result"],
                    )
                )
            )
    try:
        ddb.transact_write_items(TransactItems=writes)
    except ddb.exceptions.TransactionCanceledException:
        if "Item" not in ddb.get_item(
            TableName=table, Key=item({"pk": pk}), ConsistentRead=True
        ):
            raise
    invoke({"ack": pk})


def send(job, delay=0):
    sqs.send_message(
        QueueUrl=os.environ["QUEUE"], MessageBody=wire(job).decode(), DelaySeconds=delay
    )


def frame(body):
    if len(wire(body)) > 31000 and "game" in body:
        body = {
            **body,
            "game": {**body["game"], "move_telemetry": []},
            "telemetry_omitted": True,
        }
    return wire(body)


def deliver(event):
    p = invoke(event)
    if "lookup" in p:
        owner, gid, kind, now = p["lookup"]
        row = ddb.get_item(
            TableName=table, Key=item(dict(pk=owner + "#" + gid)), ConsistentRead=True
        ).get("Item")
        if not row or row.get("kind", {}).get("S") != "owned":
            return {"code": "UNAUTHORIZED_OWNER"}
        if kind != "sync.request":
            return {"code": "GAME_ALREADY_FINISHED"}
        g = json.loads(
            json.dumps(TypeDeserializer().deserialize(row["game"]), default=int)
        )
        if g["owner_id"] != owner or not g["finalized"] or g["game_id"] != gid:
            return {"code": "UNAUTHORIZED_OWNER"}
        return dict(type="sync.state", game=g, server_time=now)
    body = p.get("body", {})
    if p.get("archive"):
        archive(p["archive"])
    if "timer" in p:
        t = p["timer"]
        if t["due"] - t["now"] <= 900000:
            send(
                dict(type="timeout", game_id=t["game_id"]),
                min(900, math.ceil(max(0, t["due"] - t["now"]) / 1000)),
            )
    for cid in p.get("targets", []):
        try:
            socket.post_to_connection(ConnectionId=cid, Data=frame(body))
        except socket.exceptions.GoneException:
            invoke(dict(cid=cid, request={"type": "disconnect"}))
        except ClientError:
            print("delivery failure")
    return {**p.get("rejection", body), **p.get("private", {})}


def worker(e, ctx):
    for rec in e["Records"]:
        job = json.loads(rec["body"])
        if job["type"] == "timeout":
            deliver(
                dict(
                    request=dict(type="tick", game_id=job["game_id"]), internal="timer"
                )
            )


def sweep(e, ctx):
    for gid in invoke({"scan": True}):
        try:
            deliver(dict(request=dict(type="tick", game_id=gid), internal="timer"))
        except Exception:
            print("deferred retry")


def reply(status, body, ws):
    return dict(
        statusCode=200 if ws else status,
        headers={
            "content-type": "application/json",
            "cache-control": "no-store",
            "x-content-type-options": "nosniff",
        },
        body=(frame(body) if ws else wire(body)).decode(),
    )


def handler(e, ctx):
    rc = e.get("requestContext", {})
    cid = rc.get("connectionId", "")
    if rc.get("eventType") == "CONNECT":
        return {"statusCode": 200}
    if rc.get("eventType") == "DISCONNECT":
        deliver(dict(cid=cid, request={"type": "disconnect"}))
        return {"statusCode": 200}
    raw = e.get("body") or ""
    try:
        if e.get("isBase64Encoded"):
            raw = base64.b64decode(raw).decode()
        if len(raw.encode()) > 12288:
            return reply(413, {"code": "LIMIT"}, cid)
        q = proof.parse(raw)
        if isinstance(q, dict) and q.get("protocol") == 1 and len(raw.encode()) > 8192:
            return reply(413, {"code": "LIMIT"}, cid)
        if (
            not isinstance(q, dict)
            or type(q.get("protocol")) != int
            or q["protocol"] not in (1, 2)
        ):
            raise ValueError()
    except (ValueError, RecursionError):
        return reply(400, {"code": "BAD_REQUEST"}, cid)
    signed = q["protocol"] == 2
    if signed:
        if set(q) != {"protocol", "public_key", "signature", "payload"} or not all(
            isinstance(q[k], str) for k in ("public_key", "signature", "payload")
        ):
            return reply(400, {"code": "BAD_REQUEST"}, cid)
    elif "type" not in q:
        if set(q) - {"protocol", "moves", "fen", "uci"}:
            return reply(400, {"code": "BAD_REQUEST"}, cid)
        result = rust(q)
        if not result:
            return reply(400, {"code": "BAD_REQUEST"}, cid)
        return reply(*result, cid)
    fields = {
        "game.create": {
            "players",
            "creator_color",
            "initial_fen",
            "mode",
            "rated",
            "time_control",
        },
        "game.join": {"game_id", "invite"},
        "move.submit": {"game_id", "revision", "uci", "ply", "client_sent_at"},
        "game.action": {"game_id", "revision", "action", "intended_uci", "ply"},
        "game.finalize": {"game_id", "revision"},
        "sync.request": {"game_id"},
    }
    kind = q.get("type")
    if not signed and (
        not isinstance(kind, str)
        or kind not in fields
        or set(q) - fields[kind] - {"type", "protocol", "actor_id", "token"}
    ):
        return reply(400, {"code": "BAD_REQUEST"}, cid)
    try:
        source = (
            rc.get("http", {}).get("sourceIp")
            or rc.get("identity", {}).get("sourceIp")
            or "unknown"
        )
        data = deliver(
            dict(
                envelope=q if signed else proof.sign_board(q),
                sandbox=not signed,
                cid=cid,
                source=hashlib.sha256(source.encode()).hexdigest(),
            )
        )
    except Exception:
        print("transport or storage unavailable")
        return reply(503, {"code": "UNAVAILABLE"}, cid)
    code = data.get("code")
    status = 200
    if code:
        if code == "UNAUTHORIZED_OWNER":
            data = {"code": code}
        status = {
            "UNAUTHORIZED_ACTOR": 403,
            "UNAUTHORIZED_OWNER": 403,
            "RATE_LIMITED": 429,
            "REPLAY": 409,
            "STALE_PLY": 409,
            "STALE_REVISION": 409,
            "GAME_ALREADY_FINISHED": 409,
            "GAME_IN_REVIEW": 409,
            "ROOM_FULL": 409,
            "OUT_OF_TURN": 409,
            "BAD_REQUEST": 400,
            "UNAVAILABLE": 503,
        }.get(code, 422)
    return reply(status, data, cid)
