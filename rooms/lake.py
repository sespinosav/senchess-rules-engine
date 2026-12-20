import boto3, json, datetime, os, io
import pyarrow as pa
import pyarrow.parquet as pq
from boto3.dynamodb.types import TypeDeserializer


def handler(event, ctx):
    for rec in event["Records"]:
        raw = rec["dynamodb"].get("NewImage", {})
        if raw.get("kind", {}).get("S") != "game":
            continue
        g = json.loads(
            json.dumps(TypeDeserializer().deserialize(raw["game"]), default=int)
        )
        date = datetime.datetime.fromtimestamp(
            g["ended_at"] / 1000, datetime.timezone.utc
        )
        key = f"games/year={date:%Y}/month={date:%m}/day={date:%d}/mode={g['mode']}/{g['game_id']}.parquet"
        meta = {
            k: g[k]
            for k in [
                "game_id",
                "is_custom_fen",
                "rated",
                "initial_fen",
                "created_at",
                "ended_at",
            ]
        }
        meta.update(
            result=g["result"]["reason"],
            winner=g["result"]["winner"],
            final_fen=g["board"]["fen"],
            time_control=g["time_control"]["type"],
        )
        rows = [{**meta, **move} for move in g["move_telemetry"] or [{}]]
        schema = pa.schema(
            [
                (k, pa.string())
                for k in [
                    "game_id",
                    "initial_fen",
                    "result",
                    "winner",
                    "final_fen",
                    "time_control",
                    "uci",
                    "san",
                ]
            ]
            + [
                (k, pa.int64())
                for k in [
                    "created_at",
                    "ended_at",
                    "ply",
                    "elapsed_ms",
                    "server_received_at",
                    "eval_cp",
                    "engine_ns",
                ]
            ]
            + [(k, pa.bool_()) for k in ["is_custom_fen", "rated", "is_engine"]]
        )
        f = io.BytesIO()
        pq.write_table(pa.Table.from_pylist(rows, schema), f, compression="snappy")
        boto3.client("s3").put_object(
            Bucket=os.environ["BUCKET"], Key=key, Body=f.getvalue()
        )
