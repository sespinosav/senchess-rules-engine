"""Stage immutable artifacts, review a CloudFormation change set, then execute it."""

import argparse
import base64
import hashlib
import os
from pathlib import Path
import time
import uuid

import boto3
from botocore.exceptions import ClientError

STACKS = {
    "rooms": "senchess-rooms",
    "sessions": "senchess-sessions",
    "runtime": "senchess-rules-runtime",
    "domain": "senchess-engine-domain",
}
READY = {
    "CREATE_COMPLETE",
    "IMPORT_COMPLETE",
    "UPDATE_COMPLETE",
    "UPDATE_ROLLBACK_COMPLETE",
}
PACKAGES = ("web", "referee", "delivery", "analytics")


def artifact(s3, bucket, account, path):
    data = path.read_bytes()
    digest = hashlib.sha256(data)
    checksum = base64.b64encode(digest.digest()).decode()
    obj = dict(
        Bucket=bucket,
        Key=f"build/rules/{digest.hexdigest()}.zip",
        ExpectedBucketOwner=account,
    )
    try:
        s3.put_object(**obj, Body=data, IfNoneMatch="*", ChecksumSHA256=checksum)
    except ClientError as exc:
        if exc.response["Error"]["Code"] not in ("PreconditionFailed", "412"):
            raise
    if s3.head_object(**obj, ChecksumMode="ENABLED").get("ChecksumSHA256") != checksum:
        raise ValueError("Artifact checksum mismatch")
    return digest.hexdigest()


def stack(cf, key):
    try:
        return cf.describe_stacks(StackName=STACKS[key])["Stacks"][0]
    except ClientError as exc:
        error = exc.response["Error"]
        if error["Code"] == "ValidationError" and "does not exist" in error["Message"]:
            return None
        raise


def outputs(cf, key):
    current = stack(cf, key)
    if not current or current["StackStatus"] not in READY:
        raise ValueError(f"Finish the {key} stack first")
    return {x["OutputKey"]: x["OutputValue"] for x in current["Outputs"]}


def values(session, cf, args, account, create):
    if args.stack == "rooms":
        return {}
    if args.stack == "sessions":
        vpc = cf.describe_stack_resource(
            StackName=STACKS["rooms"], LogicalResourceId="Network"
        )["StackResourceDetail"]["PhysicalResourceId"]
        tables = session.client("ec2").describe_route_tables(
            Filters=[dict(Name="vpc-id", Values=[vpc])]
        )["RouteTables"]
        if len(tables) != 1 or not any(a["Main"] for a in tables[0]["Associations"]):
            raise ValueError("Review private route tables")
        return dict(Network=vpc, PrivateRoutes=tables[0]["RouteTableId"])
    if args.stack == "domain":
        result = dict(Api=outputs(cf, "runtime")["HttpApiId"])
        if create:
            result["Zone"] = os.environ["HOSTED_ZONE_ID"]
        return result

    sessions = stack(cf, "sessions")
    if not sessions or sessions["StackStatus"] not in READY:
        raise ValueError("Finish the sessions stack first")
    base = outputs(cf, "rooms")
    result = {
        k: base[k]
        for k in ("Bucket", "First", "Second", "Group", "Endpoint", "Stream", "Jobs")
    }
    if create:
        if set(args.packages) != set(PACKAGES):
            raise ValueError("A new runtime needs all four packages")
        result["BoardOwner"] = os.environ["BOARD_OWNER_FINGERPRINT"]
    for package in args.packages:
        result[package.title() + "Sha"] = artifact(
            session.client("s3"),
            base["Bucket"],
            account,
            Path(os.environ["BUILD"]) / (package + ".zip"),
        )
    return result


def changes(cf, name, change_set):
    while True:
        plan = cf.describe_change_set(StackName=name, ChangeSetName=change_set)
        if plan["Status"] not in ("CREATE_PENDING", "CREATE_IN_PROGRESS"):
            break
        time.sleep(3)
    if plan["Status"] != "CREATE_COMPLETE":
        reason = plan.get("StatusReason", "Missing change set")
        if (
            "didn't contain changes" in reason
            or "No updates are to be performed" in reason
        ):
            print("No changes")
            return None
        raise ValueError(reason)
    if (
        plan["StackName"] != name
        or plan["ExecutionStatus"] != "AVAILABLE"
        or plan.get("NextToken")
    ):
        raise ValueError("Unexpected stack or incomplete plan")
    for item in plan["Changes"]:
        change = item["ResourceChange"]
        print(change["Action"], change["LogicalResourceId"], change.get("Scope", []))
        if (
            change["Action"] not in ("Add", "Modify")
            or change.get("Replacement", "False") != "False"
        ):
            raise ValueError(
                "A removal or possible replacement requires separate review"
            )
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "apply"))
    parser.add_argument("stack", choices=STACKS)
    parser.add_argument("--packages", nargs="+", choices=PACKAGES, default=[])
    parser.add_argument("--change-set")
    args = parser.parse_args()
    if args.packages and (args.stack != "runtime" or args.action != "plan"):
        parser.error("Use --packages only with plan runtime")
    if (args.action == "apply") != bool(args.change_set):
        parser.error("Only apply requires --change-set NAME")
    session = boto3.Session(region_name="us-east-1")
    account = session.client("sts").get_caller_identity()["Account"]
    if account != os.environ["DEPLOY_ACCOUNT"]:
        raise ValueError("Account mismatch")
    cf = session.client("cloudformation")
    name = STACKS[args.stack]
    prior = stack(cf, args.stack)
    create = not prior or prior["StackStatus"] == "REVIEW_IN_PROGRESS"
    if args.action == "plan":
        body = Path(__file__).with_name(args.stack + ".yaml").read_text()
        definitions = cf.validate_template(TemplateBody=body).get("Parameters", [])
        params = values(session, cf, args, account, create)
        entries = []
        for definition in definitions:
            key = definition["ParameterKey"]
            if key in params:
                entries.append(dict(ParameterKey=key, ParameterValue=params[key]))
            elif not create:
                entries.append(dict(ParameterKey=key, UsePreviousValue=True))
            elif "DefaultValue" not in definition:
                raise ValueError(f"Missing {key}")
        args.change_set = "rules-" + uuid.uuid4().hex
        cf.create_change_set(
            StackName=name,
            ChangeSetName=args.change_set,
            TemplateBody=body,
            Parameters=entries,
            ChangeSetType="CREATE" if create else "UPDATE",
            Capabilities=["CAPABILITY_NAMED_IAM"],
        )
        if changes(cf, name, args.change_set):
            print(
                f"Review {name} then run python infra/deploy.py apply {args.stack} --change-set {args.change_set}"
            )
    else:
        plan = changes(cf, name, args.change_set)
        if not plan:
            return
        cf.execute_change_set(ChangeSetName=plan["ChangeSetId"])
        waiter = "stack_create_complete" if create else "stack_update_complete"
        cf.get_waiter(waiter).wait(
            StackName=name, WaiterConfig={"Delay": 6, "MaxAttempts": 400}
        )
        print(name, stack(cf, args.stack)["StackStatus"])


if __name__ == "__main__":
    main()
