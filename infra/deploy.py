"""Deploy the Senchess practice endpoint from the repository root."""

import json, time, os
from pathlib import Path
import boto3

region = "us-east-1"
name = "senchess-engine-v1"
tags = {"Project": "Senchess"}
session = boto3.Session(region_name=region)
iam, fn, api, logs = map(session.client, ["iam", "lambda", "apigatewayv2", "logs"])
account = session.client("sts").get_caller_identity()["Account"]
assert account == os.environ["DEPLOY_ACCOUNT"]
trust = dict(
    Version="2012-10-17",
    Statement=[
        dict(
            Effect="Allow",
            Principal={"Service": "lambda.amazonaws.com"},
            Action="sts:AssumeRole",
        )
    ],
)
try:
    role = iam.get_role(RoleName=name)["Role"]
    assert {"Key": "Project", "Value": "Senchess"} in role["Tags"]
except iam.exceptions.NoSuchEntityException:
    role = iam.create_role(
        RoleName=name,
        AssumeRolePolicyDocument=json.dumps(trust),
        Tags=[dict(Key="Project", Value="Senchess")],
    )["Role"]
group = "/aws/lambda/" + name
try:
    logs.create_log_group(logGroupName=group, tags=tags)
except logs.exceptions.ResourceAlreadyExistsException:
    pass
logs.put_retention_policy(logGroupName=group, retentionInDays=7)
policy = dict(
    Version="2012-10-17",
    Statement=[
        dict(
            Effect="Allow",
            Action=["logs:CreateLogStream", "logs:PutLogEvents"],
            Resource=f"arn:aws:logs:{region}:{account}:log-group:{group}:*",
        )
    ],
)
iam.put_role_policy(
    RoleName=name, PolicyName="OwnLogs", PolicyDocument=json.dumps(policy)
)
bundle = Path("target/engine.zip").read_bytes()
try:
    existing = fn.get_function(FunctionName=name)
    assert existing["Tags"]["Project"] == "Senchess"
    result = fn.update_function_code(FunctionName=name, ZipFile=bundle, Publish=True)
    fn.get_waiter("function_updated_v2").wait(FunctionName=name)
except fn.exceptions.ResourceNotFoundException:
    for i in range(10):
        try:
            result = fn.create_function(
                FunctionName=name,
                Runtime="provided.al2023",
                Architectures=["arm64"],
                Handler="bootstrap",
                MemorySize=512,
                Timeout=4,
                Role=role["Arn"],
                Code=dict(ZipFile=bundle),
                Tags=tags,
                Publish=True,
            )
            break
        except fn.exceptions.InvalidParameterValueException:
            if i == 9:
                raise
            time.sleep(4)
    fn.get_waiter("function_active_v2").wait(FunctionName=name)
arn = result["FunctionArn"].split(":" + name)[0] + ":" + name
print("Lambda version", result["Version"], flush=True)
for kind in ["HTTP", "WEBSOCKET"]:
    ws = kind == "WEBSOCKET"
    title = name + "-" + kind.lower()
    gateways = [
        x
        for page in api.get_paginator("get_apis").paginate()
        for x in page["Items"]
        if x["Name"] == title
    ]
    gateway = (
        gateways[0]
        if gateways
        else api.create_api(
            Name=title,
            ProtocolType=kind,
            Tags=tags,
            **({"RouteSelectionExpression": "$request.body.action"} if ws else {}),
        )
    )
    assert gateway["Tags"]["Project"] == "Senchess"
    key = gateway["ApiId"]
    args = dict(ApiId=key)
    try:
        fn.add_permission(
            FunctionName=name,
            StatementId="gateway-" + key,
            Action="lambda:InvokeFunction",
            Principal="apigateway.amazonaws.com",
            SourceArn=f"arn:aws:execute-api:{region}:{account}:{key}/*",
        )
    except fn.exceptions.ResourceConflictException:
        pass
    integrations = api.get_integrations(**args)["Items"]
    uri = f"arn:aws:apigateway:{region}:lambda:path/2015-03-31/functions/{arn}/invocations"
    integration = (
        integrations[0]
        if integrations
        else api.create_integration(
            **args,
            IntegrationType="AWS_PROXY",
            IntegrationMethod="POST",
            IntegrationUri=uri,
            **({} if ws else {"PayloadFormatVersion": "2.0"}),
        )
    )
    routes = api.get_routes(**args)["Items"]
    route = (
        routes[0]
        if routes
        else api.create_route(
            **args,
            RouteKey="$default",
            Target="integrations/" + integration["IntegrationId"],
            **({"RouteResponseSelectionExpression": "$default"} if ws else {}),
        )
    )
    if ws:
        routeargs = dict(**args, RouteId=route["RouteId"])
        if not api.get_route_responses(**routeargs)["Items"]:
            api.create_route_response(**routeargs, RouteResponseKey="$default")
    stage = "live" if ws else "$default"
    if not api.get_stages(**args)["Items"]:
        api.create_stage(
            **args,
            StageName=stage,
            AutoDeploy=True,
            DefaultRouteSettings=dict(
                ThrottlingBurstLimit=60, ThrottlingRateLimit=25.0
            ),
            Tags=tags,
        )
    print(gateway["ApiEndpoint"] + ("/live" if ws else ""), flush=True)
    if not ws:
        http = key
print("HTTP API ID for domain stack", http)
