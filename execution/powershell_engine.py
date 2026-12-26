import shutil
import subprocess
import time

from execution.command_validator import CommandValidator
from execution.permission_manager import PermissionManager
from execution.execution_logger import ExecutionLogger


class PowerShellEngine:
    """Executes exact allowlisted read-only PowerShell commands."""

    VERSION = "1.1"
    MAX_OUTPUT_LENGTH = 4000

    # Fixed scripts only. Never construct scripts from user input.
    COMMAND_SCRIPTS = {
        "Get-Date": "Get-Date",
        "Get-Location": "Get-Location",
        "Get-Process": (
            "Get-Process | Select-Object -First 20 Name, Id, CPU"
        ),
        "Get-Service": (
            "Get-Service | Select-Object -First 20 Name, Status"
        ),
        "Get-Culture": "Get-Culture",
        "Get-ComputerInfo": (
            "Get-ComputerInfo | Select-Object "
            "WindowsProductName, WindowsVersion, OsArchitecture"
        ),
    }

    def __init__(
        self,
        validator=None,
        permission_manager=None,
        logger=None,
        powershell_exe=None,
        timeout=10,
        runner=None,
    ):
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or timeout <= 0
            or timeout > 60
        ):
            raise ValueError(
                "timeout must be between 0 and 60 seconds."
            )

        self.validator = validator or CommandValidator()
        self.permission_manager = (
            permission_manager or PermissionManager()
        )
        self.logger = logger or ExecutionLogger()
        self.powershell_exe = (
            powershell_exe
            or shutil.which("powershell.exe")
            or "powershell.exe"
        )
        self.timeout = float(timeout)
        self.runner = runner or subprocess.run

    def execute(self, command, approved=False):
        started = time.perf_counter()

        validation = self.validator.validate(command)

        if not validation.get("valid"):
            return self._finish(
                command,
                "rejected",
                started,
                reason=validation.get(
                    "reason", "Command rejected."
                ),
            )

        approved_command = validation["command"]
        script = self.COMMAND_SCRIPTS.get(approved_command)

        if script is None:
            return self._finish(
                approved_command,
                "rejected",
                started,
                reason="No fixed script mapping exists.",
            )

        permission = self.permission_manager.check(
            approved_command,
            approved=approved,
        )

        if not permission.get("allowed"):
            reason = permission.get(
                "reason", "Permission denied."
            )

            status = (
                "approval_required"
                if "approval" in reason.lower()
                else "rejected"
            )

            return self._finish(
                approved_command,
                status,
                started,
                reason=reason,
            )

        args = [
            self.powershell_exe,
            "-NoLogo",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Restricted",
            "-Command",
            script,
        ]

        try:
            completed = self.runner(
                args,
                shell=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                stdin=subprocess.DEVNULL,
                check=False,
            )

            output = (completed.stdout or "")[
                :self.MAX_OUTPUT_LENGTH
            ]
            error_output = (completed.stderr or "")[
                :self.MAX_OUTPUT_LENGTH
            ]

            if completed.returncode != 0:
                return self._finish(
                    approved_command,
                    "error",
                    started,
                    reason=(
                        error_output
                        or "PowerShell returned a non-zero exit code."
                    ),
                    return_code=completed.returncode,
                    output=output,
                )

            return self._finish(
                approved_command,
                "success",
                started,
                reason="Command completed.",
                return_code=completed.returncode,
                output=output,
            )

        except subprocess.TimeoutExpired:
            return self._finish(
                approved_command,
                "timeout",
                started,
                reason="Execution time limit exceeded.",
            )

        except Exception as exc:
            return self._finish(
                approved_command,
                "error",
                started,
                reason="{}: {}".format(
                    type(exc).__name__,
                    str(exc)[:500],
                ),
            )

    def _finish(
        self,
        command,
        status,
        started,
        reason=None,
        return_code=None,
        output=None,
    ):
        elapsed = max(
            0.0,
            time.perf_counter() - started,
        )

        try:
            self.logger.record(
                command=command,
                status=status,
                duration_seconds=elapsed,
                reason=reason,
                return_code=return_code,
                output=output,
            )
        except Exception:
            pass

        return {
            "engine_version": self.VERSION,
            "success": status == "success",
            "status": status,
            "command": command,
            "duration_seconds": round(elapsed, 6),
            "return_code": return_code,
            "output": output,
            "reason": reason,
        }