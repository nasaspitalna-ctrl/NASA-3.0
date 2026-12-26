import subprocess
import tempfile
import unittest

from pathlib import Path

from execution.powershell_engine import PowerShellEngine
from execution.permission_manager import PermissionManager
from execution.execution_logger import ExecutionLogger


class FakeCompleted:
    def __init__(self, stdout="TEST OUTPUT", stderr="", returncode=0):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


class PowerShellEngineV11Tests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.logger = ExecutionLogger(
            Path(self.temp.name) / "engine_v11.jsonl"
        )
        self.calls = []

        def fake_runner(args, **kwargs):
            self.calls.append((args, kwargs))
            return FakeCompleted()

        self.runner = fake_runner

    def tearDown(self):
        self.temp.cleanup()

    def test_explicit_approval_allows_execution(self):
        permissions = PermissionManager(
            mode=PermissionManager.APPROVAL_REQUIRED
        )
        engine = PowerShellEngine(
            permission_manager=permissions,
            logger=self.logger,
            runner=self.runner,
        )

        result = engine.execute("Get-Date", approved=True)

        self.assertTrue(result["success"])
        self.assertEqual(len(self.calls), 1)

    def test_integer_one_is_not_approval(self):
        permissions = PermissionManager(
            mode=PermissionManager.APPROVAL_REQUIRED
        )
        engine = PowerShellEngine(
            permission_manager=permissions,
            logger=self.logger,
            runner=self.runner,
        )

        result = engine.execute("Get-Date", approved=1)

        self.assertEqual(result["status"], "approval_required")
        self.assertEqual(len(self.calls), 0)

    def test_output_is_saved_to_log(self):
        engine = PowerShellEngine(
            logger=self.logger,
            runner=self.runner,
        )

        result = engine.execute("Get-Date")
        events = self.logger.get_events()

        self.assertTrue(result["success"])
        self.assertEqual(events[-1]["output"], "TEST OUTPUT")

    def test_fixed_mapping_is_used(self):
        engine = PowerShellEngine(
            logger=self.logger,
            runner=self.runner,
        )

        engine.execute("Get-Process")

        args = self.calls[0][0]
        self.assertEqual(
            args[-1],
            PowerShellEngine.COMMAND_SCRIPTS["Get-Process"],
        )
        self.assertIn("Select-Object", args[-1])

    def test_all_mapped_commands_are_allowlisted(self):
        from execution.command_validator import CommandValidator

        validator = CommandValidator()

        for command in PowerShellEngine.COMMAND_SCRIPTS:
            self.assertTrue(validator.validate(command)["valid"])

    def test_output_is_truncated_before_logging(self):
        def long_runner(args, **kwargs):
            return FakeCompleted(stdout="X" * 10000)

        engine = PowerShellEngine(
            logger=self.logger,
            runner=long_runner,
        )

        result = engine.execute("Get-Date")
        events = self.logger.get_events()

        self.assertEqual(
            len(result["output"]),
            PowerShellEngine.MAX_OUTPUT_LENGTH,
        )
        self.assertEqual(
            len(events[-1]["output"]),
            ExecutionLogger.MAX_TEXT_LENGTH,
        )


if __name__ == "__main__":
    unittest.main()