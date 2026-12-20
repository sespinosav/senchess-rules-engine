"""Run from repo root with AWS credentials and the verified artifact directory in BUILD."""

from pathlib import Path
import secrets, base64, subprocess, hashlib
import io, json, time, os, boto3, zipfile, sys
from botocore.exceptions import ClientError

s = boto3.Session(region_name="us-east-1")
iam, fn, api, logs, s3, cf, sqs, ev, glue = map(
    s.client,
    [
        "iam",
        "lambda",
        "apigatewayv2",
        "logs",
        "s3",
        "cloudformation",
        "sqs",
        "events",
        "glue",
    ],
)
account = s.client("sts").get_caller_identity()["Account"]
assert account == os.environ["DEPLOY_ACCOUNT"]
stack = cf.describe_stacks(StackName="senchess-rooms")["Stacks"][0]
assert stack["StackStatus"] in {"CREATE_COMPLETE", "UPDATE_COMPLETE"}
o = {e["OutputKey"]: e["OutputValue"] for e in stack["Outputs"]}
build = Path(os.environ["BUILD"])
bucket = o["Bucket"]
http = os.getenv("HTTP_API", "9uwowniga4")
ws = os.getenv("WS_API", "4tfufg45ud")
socket = f"https://{ws}.execute-api.us-east-1.amazonaws.com/live"
tag = {"Project": "Senchess"}
tags = [dict(Key="Project", Value="Senchess")]


def arn(service, resource):
    return f"arn:aws:{service}:us-east-1:{account}:{resource}"


def rule(actions, res):
    return dict(Effect="Allow", Action=actions.split(), Resource=res)


table = arn("dynamodb", "table/senchess-history")
queue = arn("sqs", "senchess-cpu")
hot = arn("lambda", "function:senchess-referee")
edge = [
    rule("lambda:InvokeFunction", hot),
    rule("sqs:SendMessage", queue),
    rule("dynamodb:PutItem dynamodb:GetItem", table),
    rule(
        "execute-api:ManageConnections",
        arn("execute-api", f"{ws}/live/POST/@connections/*"),
    ),
]


parameter = "/senchess/board/ml-dsa-44"


def board_owner():
    ssm = s.client("ssm")
    try:
        seed = ssm.get_parameter(Name=parameter, WithDecryption=True)["Parameter"][
            "Value"
        ]
    except ssm.exceptions.ParameterNotFound:
        seed = base64.b64encode(secrets.token_bytes(32)).decode()
        ssm.put_parameter(Name=parameter, Type="SecureString", Value=seed, Tags=tags)
    msg = json.dumps(dict(proof="sign", seed=seed, message="public key identification"))
    proof = json.loads(
        subprocess.check_output(["target/release/referee"], input=msg.encode())
    )
    return hashlib.sha256(base64.b64decode(proof["public_key"])).hexdigest()


def deploy(name, handler, files, policy, mem=512, timeout=15, vpc=False, base=None):
    name = "senchess-" + name
    group = "/aws/lambda/" + name
    try:
        logs.create_log_group(logGroupName=group, tags=tag)
    except logs.exceptions.ResourceAlreadyExistsException:
        pass
    logs.put_retention_policy(logGroupName=group, retentionInDays=7)
    try:
        role = iam.get_role(RoleName=name)["Role"]
        assert tags[0] in role["Tags"]
    except iam.exceptions.NoSuchEntityException:
        trust = dict(
            Version="2012-10-17",
            Statement=[
                dict(
                    Effect="Allow",
                    Principal=dict(Service="lambda.amazonaws.com"),
                    Action="sts:AssumeRole",
                )
            ],
        )
        role = iam.create_role(
            RoleName=name, Tags=tags, AssumeRolePolicyDocument=json.dumps(trust)
        )["Role"]
    policy = policy + [
        rule(
            "logs:CreateLogStream logs:PutLogEvents",
            arn("logs", "log-group:" + group + ":*"),
        )
    ]
    if vpc:
        policy.append(
            rule(
                "ec2:CreateNetworkInterface ec2:DescribeNetworkInterfaces ec2:DescribeSubnets ec2:DeleteNetworkInterface ec2:AssignPrivateIpAddresses ec2:UnassignPrivateIpAddresses",
                "*",
            )
        )
    iam.put_role_policy(
        RoleName=name,
        PolicyName="Senchess",
        PolicyDocument=json.dumps(dict(Version="2012-10-17", Statement=policy)),
    )
    buffer = io.BytesIO((build / base).read_bytes() if base else b"")
    with zipfile.ZipFile(buffer, "a", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write("rooms/" + f, f)
        if "engine.py" in files:
            z.write("target/aarch64-unknown-linux-musl/release/referee", "referee")
        if vpc:
            for f in (build / "redislib/redis").rglob("*.py"):
                z.write(f, f.relative_to(build / "redislib"))
    if base:
        code = dict(S3Bucket=bucket, S3Key="build/" + name + ".zip")
        buffer.seek(0)
        s3.upload_fileobj(buffer, bucket, code["S3Key"])
    else:
        code = {"ZipFile": buffer.getvalue()}
    conf = dict(
        FunctionName=name,
        MemorySize=mem,
        Timeout=timeout,
        Role=role["Arn"],
        Handler=handler,
        Runtime="python3.12",
        Environment={
            "Variables": (
                {"CACHE": o["Endpoint"], "BOARD_OWNER": board_owner()}
                if vpc
                else {"QUEUE": o["Jobs"], "SOCKET": socket, "BUCKET": bucket}
            )
        },
    )
    if vpc:
        conf.update(
            VpcConfig=dict(
                SubnetIds=[o["First"], o["Second"]], SecurityGroupIds=[o["Group"]]
            )
        )
    try:
        old = fn.get_function(FunctionName=name)
        assert old["Tags"]["Project"] == "Senchess"
        fn.get_waiter("function_active_v2").wait(FunctionName=name)
        fn.update_function_code(
            FunctionName=name,
            Architectures=["arm64"],
            **code,
        )
        fn.get_waiter("function_updated_v2").wait(FunctionName=name)
        fn.update_function_configuration(**conf)
        fn.get_waiter("function_updated_v2").wait(FunctionName=name)
    except fn.exceptions.ResourceNotFoundException:
        for i in range(12):
            try:
                fn.create_function(
                    **conf,
                    Architectures=["arm64"],
                    Code=code,
                    Tags=tag,
                )
                break
            except fn.exceptions.InvalidParameterValueException:
                if i == 11:
                    raise
                time.sleep(4)
    print("deployed", name, flush=True)


def allow(name, id, service, source):
    try:
        fn.add_permission(
            FunctionName=name,
            StatementId=id,
            Action="lambda:InvokeFunction",
            Principal=service + ".amazonaws.com",
            SourceArn=source,
        )
    except fn.exceptions.ResourceConflictException:
        pass


def mapping(name, source, **args):
    if not fn.list_event_source_mappings(FunctionName=name, EventSourceArn=source)[
        "EventSourceMappings"
    ]:
        fn.create_event_source_mapping(FunctionName=name, EventSourceArn=source, **args)


tasks = sys.argv[1:]
if "hot" in tasks:
    deploy(
        "referee",
        "hot.handler",
        [
            "engine.py",
            "proof.py",
            "owned.py",
            "sessions.py",
            "game.py",
            "hot.py",
            "limit.lua",
            "store.lua",
            "read.lua",
        ],
        [
            rule(
                "dynamodb:GetItem dynamodb:PutItem",
                arn("dynamodb", "table/senchess-sessions"),
            )
        ],
        vpc=True,
    )
if "edge" in tasks:
    deploy(
        "delivery",
        "edge.handler",
        ["edge.py", "engine.py", "proof.py"],
        edge + [rule("ssm:GetParameter", arn("ssm", "parameter" + parameter))],
    )
if "timers" in tasks:
    deploy(
        "cpu",
        "edge.worker",
        ["edge.py", "engine.py", "proof.py"],
        edge
        + [rule("sqs:ReceiveMessage sqs:DeleteMessage sqs:GetQueueAttributes", queue)],
        512,
        25,
    )
if "lake" in tasks:
    deploy(
        "analytics",
        "lake.handler",
        ["lake.py"],
        [
            rule(
                "dynamodb:DescribeStream dynamodb:GetRecords dynamodb:GetShardIterator dynamodb:ListStreams",
                o["Stream"],
            ),
            rule("s3:PutObject", "arn:aws:s3:::" + bucket + "/games/*"),
            rule("sqs:SendMessage", arn("sqs", "senchess-failures")),
        ],
        1024,
        60,
        base="arrow.zip",
    )
if "sweep" in tasks:
    deploy("sweep", "edge.sweep", ["edge.py", "engine.py", "proof.py"], edge, 512, 60)
if "wire" in tasks:
    for name in [
        "senchess-referee",
        "senchess-analytics",
        "senchess-cpu",
        "senchess-sweep",
        "senchess-delivery",
    ]:
        fn.get_waiter("function_active_v2").wait(FunctionName=name)
    mapping(
        "senchess-cpu", queue, BatchSize=1, ScalingConfig=dict(MaximumConcurrency=4)
    )
    mapping(
        "senchess-analytics",
        o["Stream"],
        StartingPosition="TRIM_HORIZON",
        BatchSize=10,
        BisectBatchOnFunctionError=True,
        MaximumRetryAttempts=6,
        DestinationConfig={
            "OnFailure": {"Destination": arn("sqs", "senchess-failures")}
        },
    )
    ruleid = "senchess-sweep"
    timer = ev.put_rule(
        Name=ruleid, ScheduleExpression="rate(1 minute)", State="ENABLED", Tags=tags
    )
    allow(ruleid, "sweep", "events", timer["RuleArn"])
    ev.put_targets(
        Rule=ruleid,
        Targets=[dict(Id="scan", Arn=arn("lambda", "function:senchess-sweep"))],
    )
if "routes" in tasks:
    for key in [http, ws]:
        allow(
            "senchess-delivery",
            "route-" + key,
            "apigateway",
            arn("execute-api", key + "/*"),
        )
        uri = (
            "arn:aws:apigateway:us-east-1:lambda:path/2015-03-31/functions/"
            + arn("lambda", "function:senchess-delivery")
            + "/invocations"
        )
        integration = next(
            (
                x
                for x in api.get_integrations(ApiId=key)["Items"]
                if x.get("IntegrationUri") == uri
            ),
            None,
        )
        if not integration:
            integration = api.create_integration(
                ApiId=key,
                IntegrationType="AWS_PROXY",
                IntegrationMethod="POST",
                IntegrationUri=uri,
                **({"PayloadFormatVersion": "2.0"} if key == http else {}),
            )
        target = "integrations/" + integration["IntegrationId"]
        for route in (
            ["POST /v1/play"]
            if key == http
            else ["$connect", "$disconnect", "$default"]
        ):
            old = next(
                (
                    x
                    for x in api.get_routes(ApiId=key)["Items"]
                    if x["RouteKey"] == route
                ),
                None,
            )
            if old:
                api.update_route(ApiId=key, RouteId=old["RouteId"], Target=target)
            else:
                api.create_route(ApiId=key, RouteKey=route, Target=target)
        print("connected", key)
