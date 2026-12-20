"""Create the private signed-session stack once, alongside senchess-rooms."""

import os
from pathlib import Path
import boto3


def deploy():
    aws = boto3.Session(region_name="us-east-1")
    account = aws.client("sts").get_caller_identity()["Account"]
    if account != os.environ["DEPLOY_ACCOUNT"]:
        raise ValueError("Account mismatch")
    cf = aws.client("cloudformation")
    vpc = cf.describe_stack_resource(
        StackName="senchess-rooms", LogicalResourceId="Network"
    )["StackResourceDetail"]["PhysicalResourceId"]
    tables = aws.client("ec2").describe_route_tables(
        Filters=[dict(Name="vpc-id", Values=[vpc])]
    )["RouteTables"]
    if len(tables) != 1 or not any(a["Main"] for a in tables[0]["Associations"]):
        raise ValueError("Check private routes")
    name = "senchess-sessions"
    cf.create_stack(
        StackName=name,
        TemplateBody=Path("infra/sessions.yaml").read_text(),
        Parameters=[
            dict(ParameterKey="Network", ParameterValue=vpc),
            dict(
                ParameterKey="PrivateRoutes", ParameterValue=tables[0]["RouteTableId"]
            ),
        ],
        Tags=[dict(Key="Project", Value="Senchess")],
    )
    cf.get_waiter("stack_create_complete").wait(
        StackName=name, WaiterConfig={"Delay": 5, "MaxAttempts": 90}
    )
    print("Private session stack ready")


if __name__ == "__main__":
    deploy()
