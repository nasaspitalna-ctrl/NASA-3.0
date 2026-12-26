import json
import unittest

from execution.execution_integration import ExecutionIntegration


class FakeValidator:
    def validate(self, command):
        if command == "Get-Date":
            return {
                "valid": True,
                "command": command,
                "reason": "Allowed",
            }
        return {
            "valid": False,
            "reason": "Rejected by fake validator",
        }


class FakePermissionManager:
    def check(self, command, approved=False):
        if command != "Get-Date":
            return {"allowed": False, "reason": "Not permitted"}

        if approved is not True:
            return {
                "allowed": False,
                "reason": "Explicit approval is required.",
            }

        return {"allowed": True, "reason": "Permission granted."}


class FakeEngine:
    def __init__(self):
        self.calls = []

    def execute(self, command, approved=False):
        self.calls.append((command, approved))
        return {
            "engine_version": "1.1",
            "success": True,
            "status": "success",
            "command": command,
            "output": "Test output",
            "return_code": 0,
            "duration_seconds": 0.1,
        }


class ExecutionIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.engine = FakeEngine()
        self.integration = ExecutionIntegration(
            validator=FakeValidator(),
            permission_manager=FakePermissionManager(),
            engine=self.engine,
        )

    def test_approval_required(self):
        result = self.integration.execute("Get-Date")

        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "approval_required")
        self.assertEqual(len(self.engine.calls), 0)

    def test_explicit_approval_allows_execution(self):
        result = self.integration.execute("Get-Date", approved=True)

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "success")
        self.assertEqual(len(self.engine.calls), 1)

    def test_invalid_command_is_rejected(self):
        result = self.integration.execute("Remove-Item")

        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(len(self.engine.calls), 0)

    def test_engine_result_is_analyzed(self):
        result = self.integration.execute("Get-Date", approved=True)

        self.assertEqual(
            result["analysis"]["execution_status"],
            "success",
        )
        self.assertEqual(result["analysis"]["return_code"], 0)

    def test_json_serialization(self):
        result = self.integration.execute("Get-Date", approved=True)
        serialized = self.integration.to_json(result)

        parsed = json.loads(serialized)
        self.assertEqual(parsed["integration_version"], "1.1")

    def test_non_string_command_is_rejected(self):
        result = self.integration.execute(None)

        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(len(self.engine.calls), 0)

    def test_engine_failure_is_reported(self):
        self.engine.execute = lambda command, approved=False: {
            "engine_version": "1.1",
            "success": False,
            "status": "error",
            "command": command,
            "output": "",
            "return_code": 1,
            "duration_seconds": 0.1,
        }

        result = self.integration.execute("Get-Date", approved=True)

        self.assertFalse(result["success"])
        self.assertEqual(result["analysis"]["execution_status"], "error")


if __name__ == "__main__":
    unittest.main()