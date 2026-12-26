import time
from pathlib import Path

from quality.project_validator import ProjectValidator
from quality.integration_validator import IntegrationValidator


class QualityEngine:
    """Coordinates static project and integration validation."""

    VERSION = "1.0"

    def __init__(self, project_validator=None, integration_validator=None):
        self.project_validator = (
            project_validator if project_validator is not None
            else ProjectValidator()
        )
        self.integration_validator = (
            integration_validator if integration_validator is not None
            else IntegrationValidator()
        )

    @staticmethod
    def _stage(name, status, duration, result=None, error=None):
        return {
            "name": name,
            "status": status,
            "duration_seconds": round(duration, 3),
            "result": result,
            "error": error,
        }

    def run(self, project_dir, planned_files):
        started = time.monotonic()
        stages = []

        root = Path(project_dir)

        if not isinstance(planned_files, (list, tuple)):
            return self._report(
                "ERROR", stages, started,
                ["planned_files must be a list or tuple."]
            )

        if not root.is_dir():
            return self._report(
                "FAIL", stages, started,
                ["Project directory does not exist."]
            )

        validators = (
            ("project_validation", self.project_validator),
            ("integration_validation", self.integration_validator),
        )

        for name, validator in validators:
            stage_started = time.monotonic()

            try:
                result = validator.validate(root, planned_files)

                if not isinstance(result, dict):
                    raise TypeError("Validator returned a non-dictionary result.")

                valid = result.get("valid")

                if not isinstance(valid, bool):
                    raise ValueError("Validator result has no boolean 'valid' field.")

                status = "PASS" if valid else "FAIL"

                stages.append(self._stage(
                    name,
                    status,
                    time.monotonic() - stage_started,
                    result=result,
                ))

            except Exception as exc:
                stages.append(self._stage(
                    name,
                    "ERROR",
                    time.monotonic() - stage_started,
                    error="{}: {}".format(type(exc).__name__, str(exc)[:500]),
                ))

        # Test execution is intentionally not part of automatic static QA.
        stages.append(self._stage(
            "test_execution",
            "SKIPPED",
            0,
            result={
                "reason": (
                    "Test execution requires a separately reviewed "
                    "and isolated test environment."
                )
            },
        ))

        statuses = [stage["status"] for stage in stages]

        if "ERROR" in statuses:
            overall = "QUALITY_ERROR"
        elif "FAIL" in statuses:
            overall = "QUALITY_FAILED"
        elif "WARNING" in statuses:
            overall = "QUALITY_PASSED_WITH_WARNINGS"
        else:
            overall = "QUALITY_PASSED_WITH_SKIPPED_STAGES"

        return self._report(overall, stages, started)

    def _report(self, status, stages, started, errors=None):
        return {
            "success": status in (
                "QUALITY_PASSED",
                "QUALITY_PASSED_WITH_WARNINGS",
                "QUALITY_PASSED_WITH_SKIPPED_STAGES",
            ),
            "status": status,
            "engine_version": self.VERSION,
            "duration_seconds": round(time.monotonic() - started, 3),
            "stages": stages,
            "errors": errors or [],
            "summary": {
                "total": len(stages),
                "passed": sum(s["status"] == "PASS" for s in stages),
                "failed": sum(s["status"] == "FAIL" for s in stages),
                "warnings": sum(s["status"] == "WARNING" for s in stages),
                "skipped": sum(s["status"] == "SKIPPED" for s in stages),
                "errors": sum(s["status"] == "ERROR" for s in stages),
            },
        }