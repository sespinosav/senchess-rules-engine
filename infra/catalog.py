"""Create the projected Athena table for completed games."""

import boto3

s = boto3.Session(region_name="us-east-1")
c = s.client("glue")
b = "senchess-lake-" + s.client("sts").get_caller_identity()["Account"] + "-us-east-1"
db = "senchess"
try:
    c.create_database(DatabaseInput={"Name": db})
except c.exceptions.AlreadyExistsException:
    pass
columns = []
for t, names in [
    ("string", "game_id initial_fen result winner final_fen time_control uci san"),
    (
        "bigint",
        "created_at ended_at ply elapsed_ms server_received_at eval_cp engine_ns",
    ),
    ("boolean", "is_custom_fen rated is_engine"),
]:
    columns.extend(dict(Name=k, Type=t) for k in names.split())
props = {
    "classification": "parquet",
    "projection.enabled": "true",
    "projection.mode.type": "enum",
    "projection.mode.values": "free_play,pvp,pve",
    "storage.location.template": "s3://"
    + b
    + "/games/year=${year}/month=${month}/day=${day}/mode=${mode}/",
}
for name, end, digits in [
    ("year", "2026,2050", "4"),
    ("month", "1,12", "2"),
    ("day", "1,31", "2"),
]:
    for k, v in [("type", "integer"), ("range", end), ("digits", digits)]:
        props["projection." + name + "." + k] = v
table = dict(
    Name="moves",
    TableType="EXTERNAL_TABLE",
    Parameters=props,
    PartitionKeys=[
        dict(Name=k, Type="string") for k in ["year", "month", "day", "mode"]
    ],
    StorageDescriptor=dict(
        Columns=columns,
        Location="s3://" + b + "/games/",
        InputFormat="org.apache.hadoop.hive.ql.io.parquet.MapredParquetInputFormat",
        OutputFormat="org.apache.hadoop.hive.ql.io.parquet.MapredParquetOutputFormat",
        SerdeInfo=dict(
            SerializationLibrary="org.apache.hadoop.hive.ql.io.parquet.serde.ParquetHiveSerDe"
        ),
    ),
)
try:
    c.create_table(DatabaseName=db, TableInput=table)
except c.exceptions.AlreadyExistsException:
    c.update_table(DatabaseName=db, TableInput=table)
