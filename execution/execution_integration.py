import json
import time

from execution.command_validator import CommandValidator
from execution.permission_manager import PermissionManager
from execution.powershell_engine import PowerShellEngine
from execution.execution_result_analyzer import ExecutionResultAnalyzer


class ExecutionIntegration:
    VERSION = "1.1"

    def __init__(
        self,
        validator=None,
        permission_manager=None,
        engine=None,
        analyzer=None,
        logger=None,
    ):
        self.validator = validator or CommandValidator()
        self.permission_manager = (
            permission_manager or PermissionManager()
        )

        self.engine = engine or PowerShellEngine(
            validator=self.validator,
            permission_manager=self.permission_manager,
            logger=logger,
        )

        self.analyzer = analyzer or ExecutionResultAnalyzer()

        # The integration logger is used only for attempts rejected
        # before the engine starts. Engine owns execution-event logging.
        self.logger = logger or getattr(self.engine, "logger", None)

    def execute(self, command, approved=False):
        started = time.perf_counter()

        validation = self.validator.validate(command)

        if not validation.get("valid", False):
            return self._rejected(
                command,
                validation.get("reason", "Command rejected."),
                started=started,
            )

        normalized_command = validation["command"]

        permission = self.permission_manager.check(
            normalized_command,
            approved=approved,
        )

        if not permission.get("allowed", False):
            reason = permission.get("reason", "Permission denied.")

            status = (
                "approval_required"
                if "approval" in reason.lower()
                else "rejected"
            )

            return self._rejected(
                normalized_command,
                reason,
                status=status,
                started=started,
            )

        execution = self.engine.execute(
            normalized_command,
            approved=approved,
        )

        try:
            analysis = self.analyzer.analyze(execution)
        except (TypeError, ValueError) as exc:
            return {
                "integration_version": self.VERSION,
                "success": False,
                "status": "analysis_error",
                "command": normalized_command,
                "execution": execution,
                "analysis": {
                    "success": False,
                    "error": str(exc),
                },
            }

        return {
            "integration_version": self.VERSION,
            "success": analysis["success"],
            "status": execution["status"],
            "command": normalized_command,
            "execution": execution,
            "analysis": analysis,
        }

    def _rejected(
        self,
        command,
        reason,
        status="rejected",
        started=None,
    ):
        result = {
            "integration_version": self.VERSION,
            "success": False,
            "status": status,
            "command": command if isinstance(command, str) else None,
            "execution": None,
            "analysis": {
                "success": False,
                "execution_status": status,
                "reason": str(reason),
                "findings": [],
            },
        }

        if self.logger is not None:
            elapsed = (
                max(0.0, time.perf_counter() - started)
                if started is not None
                else 0.0
            )

            try:
                self.logger.record(
                    command=command,
                    status=status,
                    duration_seconds=elapsed,
                    reason=reason,
                )
            except Exception as exc:
                result["audit_error"] = (
                    "Audit logging failed: {}".format(
                        type(exc).__name__
                    )
                )

        return result

    @staticmethod
    def to_json(result):
        return json.dumps(
            result,
            ensure_ascii=False,
            indent=2,
        )