import subprocess
import tempfile
import unittest

from pathlib import Path
from unittest.mock import Mock

from execution.powershell_engine import PowerShellEngine
from execution.permission_manager import PermissionManager
from execution.execution_logger import ExecutionLogger


class PowerShellEngineTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.logger = ExecutionLogger(
            Path(self.temp.name) / "execution.jsonl"
        )

        self.runner = Mock(
            return_value=subprocess.CompletedProcess(
                args=["powershell.exe"],
                returncode=0,
                stdout="test output",
                stderr="",
            )
        )

        self.engine = PowerShellEngine(
            logger=self.logger,
            powershell_exe="powershell.exe",
            runner=self.runner,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_allowed_command_executes(self):
        result = self.engine.execute("Get-Date")

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "success")
        self.runner.assert_called_once()

    def test_unknown_command_not_executed(self):
        result = self.engine.execute("Remove-Item")

        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "rejected")
        self.runner.assert_not_called()

    def test_pipeline_not_executed(self):
        result = self.engine.execute("Get-Process | Out-Host")

        self.assertEqual(result["status"], "rejected")
        self.runner.assert_not_called()

    def test_arguments_not_executed(self):
        result = self.engine.execute("Get-Process -Name python")

        self.assertEqual(result["status"], "rejected")
        self.runner.assert_not_called()

    def test_approval_required_blocks_execution(self):
        permissions = PermissionManager(
            mode=PermissionManager.APPROVAL_REQUIRED
        )

        engine = PowerShellEngine(
            permission_manager=permissions,
            logger=self.logger,
            runner=self.runner,
        )

        result = engine.execute("Get-Date")

        self.assertEqual(result["status"], "approval_required")
        self.runner.assert_not_called()

    def test_timeout_is_reported(self):
        self.runner.side_effect = subprocess.TimeoutExpired(
            cmd="powershell.exe",
            timeout=10,
        )

        result = self.engine.execute("Get-Date")

        self.assertEqual(result["status"], "timeout")

    def test_nonzero_exit_is_error(self):
        self.runner.return_value = subprocess.CompletedProcess(
            args=["powershell.exe"],
            returncode=1,
            stdout="",
            stderr="Test error",
        )

        result = self.engine.execute("Get-Date")

        self.assertEqual(result["status"], "error")
        self.assertEqual(result["return_code"], 1)

    def test_runner_exception_is_reported(self):
        self.runner.side_effect = OSError("PowerShell unavailable")

        result = self.engine.execute("Get-Date")

        self.assertEqual(result["status"], "error")

    def test_shell_is_disabled(self):
        self.engine.execute("Get-Date")

        kwargs = self.runner.call_args.kwargs
        self.assertFalse(kwargs["shell"])

    def test_execution_is_logged(self):
        self.engine.execute("Get-Date")

        events = self.logger.get_events()

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["status"], "success")

    def test_output_is_limited(self):
        self.runner.return_value = subprocess.CompletedProcess(
            args=["powershell.exe"],
            returncode=0,
            stdout="X" * 20000,
            stderr="",
        )

        result = self.engine.execute("Get-Date")

        self.assertEqual(
            len(result["output"]),
            PowerShellEngine.MAX_OUTPUT_LENGTH,
        )

    def test_invalid_timeout(self):
        with self.assertRaises(ValueError):
            PowerShellEngine(timeout=100)

    def test_command_is_not_modified(self):
        self.engine.execute("Get-Date")

        args = self.runner.call_args.args[0]
        self.assertEqual(args[-1], "Get-Date")


if __name__ == "__main__":
    unittest.main()