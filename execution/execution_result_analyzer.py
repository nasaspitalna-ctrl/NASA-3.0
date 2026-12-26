import json
from datetime import datetime, timezone


class ExecutionResultAnalyzer:
    VERSION = "1.0"
    MAX_COMMAND_LENGTH = 500
    MAX_OUTPUT_LENGTH = 4000
    MAX_PREVIEW_LENGTH = 1000

    ALLOWED_STATUSES = {
        "success",
        "error",
        "timeout",
        "rejected",
        "approval_required",
    }

    def analyze(self, result):
        if not isinstance(result, dict):
            raise TypeError("result must be a dictionary")

        status = result.get("status")
        if status not in self.ALLOWED_STATUSES:
            raise ValueError("Unsupported execution status")

        command = result.get("command", "")
        if not isinstance(command, str):
            raise TypeError("command must be a string")
        if len(command) > self.MAX_COMMAND_LENGTH:
            raise ValueError("command is too long")

        output = result.get("output", "")
        if output is None:
            output = ""
        if not isinstance(output, str):
            raise TypeError("output must be a string")
        if len(output) > self.MAX_OUTPUT_LENGTH:
            output = output[:self.MAX_OUTPUT_LENGTH]

        success_flag = result.get("success", False)
        if not isinstance(success_flag, bool):
            raise TypeError("success must be a boolean")

        return_code = result.get("return_code")
        if return_code is not None:
            if isinstance(return_code, bool) or not isinstance(return_code, int):
                raise TypeError("return_code must be an integer or None")

        duration = result.get("duration_seconds", 0.0)
        if isinstance(duration, bool) or not isinstance(duration, (int, float)):
            raise TypeError("duration_seconds must be numeric")
        if duration < 0:
            raise ValueError("duration_seconds cannot be negative")

        findings = []

        if status == "success" and not success_flag:
            findings.append("success_flag_mismatch")

        if status != "success" and success_flag:
            findings.append("success_flag_mismatch")

        if return_code not in (None, 0):
            findings.append("nonzero_return_code")

        if status == "success" and not output.strip():
            findings.append("empty_output")

        is_successful = (
            status == "success"
            and success_flag is True
            and return_code in (None, 0)
        )

        preview = output[:self.MAX_PREVIEW_LENGTH]

        report = {
            "analyzer_version": self.VERSION,
            "analyzed_at": datetime.now(timezone.utc).isoformat(),
            "command": command,
            "engine_version": result.get("engine_version"),
            "execution_status": status,
            "success": is_successful,
            "return_code": return_code,
            "duration_seconds": round(float(duration), 6),
            "output_length": len(output),
            "output_truncated": len(output) > self.MAX_PREVIEW_LENGTH,
            "output_preview": preview,
            "findings": findings,
            "summary": self._make_summary(
                status, is_successful, findings
            ),
        }

        return report

    @staticmethod
    def _make_summary(status, successful, findings):
        if successful:
            if findings:
                return "Command completed with warnings."
            return "Command completed successfully."

        if status == "timeout":
            return "Command execution timed out."
        if status == "rejected":
            return "Command was rejected by the validator."
        if status == "approval_required":
            return "Explicit approval is required."
        if "nonzero_return_code" in findings:
            return "Command returned a non-zero exit code."

        return "Command execution failed."

    def to_json(self, report):
        if not isinstance(report, dict):
            raise TypeError("report must be a dictionary")

        return json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        )