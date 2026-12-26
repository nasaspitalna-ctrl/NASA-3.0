import unittest

from execution.execution_integration import ExecutionIntegration


class FakeValidator:
    def validate(self, command):
        if command == "Get-Date":
            return {
                "valid": True,
                "command": command,
            }

        return {
            "valid": False,
            "reason": "Command is not allowed.",
        }


class FakePermissionManager:
    def check(self, command, approved=False):
        if approved:
            return {"allowed": True}

        return {
            "allowed": False,
            "reason": "Explicit approval is required.",
        }


class FakeLogger:
    def __init__(self):
        self.events = []

    def record(self, **kwargs):
        self.events.append(kwargs)
        return kwargs


class FailingLogger:
    def record(self, **kwargs):
        raise OSError("Simulated audit failure")


class FakeEngine:
    def __init__(self):
        self.calls = []
        self.logger = None

    def execute(self, command, approved=False):
        self.calls.append(command)

        return {
            "engine_version": "1.1",
            "success": True,
            "status": "success",
            "command": command,
            "output": "Test output",
            "return_code": 0,
            "duration_seconds": 0.1,
        }


class FakeAnalyzer:
    def analyze(self, execution):
        return {
            "success": execution["success"],
            "execution_status": execution["status"],
            "return_code": execution["return_code"],
        }


class ExecutionIntegrationV11Tests(unittest.TestCase):

    def setUp(self):
        self.engine = FakeEngine()
        self.logger = FakeLogger()

        self.integration = ExecutionIntegration(
            validator=FakeValidator(),
            permission_manager=FakePermissionManager(),
            engine=self.engine,
            analyzer=FakeAnalyzer(),
            logger=self.logger,
        )

    def test_rejected_command_is_logged(self):
        result = self.integration.execute("Write-Output")

        self.assertEqual(result["status"], "rejected")
        self.assertEqual(len(self.logger.events), 1)
        self.assertEqual(
            self.logger.events[0]["status"],
            "rejected",
        )
        self.assertEqual(len(self.engine.calls), 0)

    def test_approval_required_is_logged(self):
        result = self.integration.execute("Get-Date")

        self.assertEqual(result["status"], "approval_required")
        self.assertEqual(len(self.logger.events), 1)
        self.assertEqual(
            self.logger.events[0]["status"],
            "approval_required",
        )
        self.assertEqual(len(self.engine.calls), 0)

    def test_success_is_not_logged_twice(self):
        result = self.integration.execute(
            "Get-Date",
            approved=True,
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "success")
        self.assertEqual(len(self.logger.events), 0)
        self.assertEqual(len(self.engine.calls), 1)

    def test_audit_failure_is_reported(self):
        integration = ExecutionIntegration(
            validator=FakeValidator(),
            permission_manager=FakePermissionManager(),
            engine=FakeEngine(),
            analyzer=FakeAnalyzer(),
            logger=FailingLogger(),
        )

        result = integration.execute("Write-Output")

        self.assertEqual(result["status"], "rejected")
        self.assertIn("audit_error", result)

    def test_non_string_command_is_safe(self):
        result = self.integration.execute(None)

        self.assertEqual(result["status"], "rejected")
        self.assertIsNone(result["command"])
        self.assertEqual(len(self.engine.calls), 0)
        self.assertEqual(len(self.logger.events), 1)


if __name__ == "__main__":
    unittest.main()