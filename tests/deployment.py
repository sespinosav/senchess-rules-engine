"""Offline checks for artifact integrity and safe CloudFormation planning."""

import base64
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from botocore.exceptions import ClientError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "infra"))
from deploy import artifact, changes, values, STACKS


class Deployment(unittest.TestCase):
    def test_artifact_is_write_once_and_verified(self):
        client = Mock()
        data = b"test payload"
        digest = hashlib.sha256(data)
        client.head_object.return_value = {
            "ChecksumSHA256": base64.b64encode(digest.digest()).decode()
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "fixture.zip"
            path.write_bytes(data)
            self.assertEqual(
                artifact(client, "bucket", "account", path), digest.hexdigest()
            )
            request = client.put_object.call_args.kwargs
            self.assertEqual(
                request["Key"], "build/rules/" + digest.hexdigest() + ".zip"
            )
            self.assertEqual(request["IfNoneMatch"], "*")
            self.assertEqual(request["ExpectedBucketOwner"], "account")
            client.put_object.side_effect = ClientError(
                {"Error": {"Code": "PreconditionFailed"}}, "PutObject"
            )
            self.assertEqual(
                artifact(client, "bucket", "account", path), digest.hexdigest()
            )
            client.head_object.return_value = {"ChecksumSHA256": "mismatch"}
            with self.assertRaisesRegex(ValueError, "checksum"):
                artifact(client, "bucket", "account", path)

    def test_refuse_replacement_removal_wrong_stack_and_partial_review(self):
        cf = Mock()
        plan = dict(
            StackName="stack", ExecutionStatus="AVAILABLE", Status="CREATE_COMPLETE"
        )
        cf.describe_change_set.return_value = plan
        for action, impact in [
            ("Modify", "True"),
            ("Modify", "Conditional"),
            ("Remove", "False"),
        ]:
            plan["Changes"] = [
                {
                    "ResourceChange": dict(
                        Action=action, Replacement=impact, LogicalResourceId="Test"
                    )
                }
            ]
            with self.assertRaises(ValueError):
                changes(cf, "stack", "test")
        plan["Changes"] = []
        with self.assertRaises(ValueError):
            changes(cf, "other", "test")
        plan["NextToken"] = "more"
        with self.assertRaises(ValueError):
            changes(cf, "stack", "test")
        cf.execute_change_set.assert_not_called()

    def test_runtime_plan_preserves_signer_and_existing_packages(self):
        cf = Mock()
        keys = ["Bucket", "First", "Second", "Group", "Endpoint", "Stream", "Jobs"]
        cf.describe_stacks.return_value = {
            "Stacks": [
                {
                    "StackStatus": "CREATE_COMPLETE",
                    "Outputs": [dict(OutputKey=k, OutputValue=k) for k in keys],
                }
            ]
        }
        args = Mock(stack="runtime", packages=[])
        session = Mock()
        self.assertEqual(
            values(session, cf, args, "account", False), dict(zip(keys, keys))
        )
        with self.assertRaisesRegex(ValueError, "all four"):
            values(session, cf, args, "account", True)
        session.client.assert_not_called()

    def test_only_rules_stacks_are_in_scope(self):
        for name in STACKS:
            self.assertTrue(Path("infra", name + ".yaml").exists())
        self.assertNotIn("senchess-apex", STACKS.values())


if __name__ == "__main__":
    unittest.main()
