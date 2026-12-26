import json
import os
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from development.project_analyzer import ProjectAnalyzer
from development.code_generator import CodeGenerator
from quality.project_validator import ProjectValidator
from quality.integration_validator import IntegrationValidator
from quality.test_runner import TestRunner
from performance.performance_monitor import PerformanceMonitor
from quality.auto_repair_engine import AutoRepairEngine


class DevelopmentPipeline:
    """Staged development pipeline with independent QA and safe publication."""

    VERSION = "1.2"
    MAX_REPAIR_FILES = 2

    def __init__(
        self,
        analyzer=None,
        generator=None,
        validator=None,
        integration_validator=None,
        test_runner=None,
        test_execution_approved=False,
        repair_engine=None,
        memory=None,
        report_dir=None,
        max_repair_files=2,
        performance_monitor=None
    ):
        if isinstance(max_repair_files, bool) or not isinstance(max_repair_files, int):
            raise ValueError("max_repair_files must be an integer.")

        if not 0 <= max_repair_files <= self.MAX_REPAIR_FILES:
            raise ValueError("max_repair_files must be between 0 and 2.")

        self.validator = validator or ProjectValidator()
        self.integration_validator = integration_validator or IntegrationValidator()
        self.test_runner = test_runner or TestRunner()
        if not isinstance(test_execution_approved, bool):
            raise ValueError('test_execution_approved must be a boolean.')
        self.test_execution_approved = test_execution_approved
        self.analyzer = analyzer or ProjectAnalyzer()
        self.generator = generator or CodeGenerator()
        self.repair_engine = repair_engine or AutoRepairEngine(
            validator=self.validator
        )
        self.memory = memory

        self.report_dir = Path(
            report_dir or Path(__file__).resolve().parents[1]
            / "logs" / "pipeline_reports"
        )

        self.max_repair_files = max_repair_files
        self.performance_monitor = (
            performance_monitor if performance_monitor is not None
            else PerformanceMonitor()
        )

    @staticmethod
    def _utc_timestamp():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _find_repair_candidates(issues, planned_files, project_dir=None):
        """Find existing planned Python files explicitly named by diagnostics."""
        candidates = []

        for issue in issues:
            if not isinstance(issue, str):
                continue

            # Missing files cannot be repaired by the current repair engine.
            if issue.casefold().startswith("missing planned file:"):
                continue

            matches = []

            for item in planned_files:
                path = item.get("path") if isinstance(item, dict) else item

                if not isinstance(path, str) or not path.lower().endswith(".py"):
                    continue

                normalized = path.replace("\\", "/")

                if normalized.casefold() in issue.replace("\\", "/").casefold():
                    matches.append(normalized)

            if len(matches) != 1:
                continue

            candidate = matches[0]

            if project_dir is not None:
                root = Path(project_dir).resolve()
                raw_target = root.joinpath(*candidate.split("/"))

                if raw_target.is_symlink() or not raw_target.is_file():
                    continue

                target = raw_target.resolve()

                if not target.is_relative_to(root):
                    continue

            if candidate not in candidates:
                candidates.append(candidate)

        return candidates

    def _save_report(self, report):
        self.report_dir.mkdir(parents=True, exist_ok=True)

        fd, temporary_name = tempfile.mkstemp(
            prefix=".pipeline_report_",
            suffix=".tmp",
            dir=str(self.report_dir)
        )

        temporary = Path(temporary_name)

        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
                json.dump(
                    report,
                    file,
                    ensure_ascii=False,
                    indent=2
                )
                file.flush()
                os.fsync(file.fileno())

            destination = self.report_dir / (
                "pipeline_" +
                datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
                + ".json"
            )

            os.replace(str(temporary), str(destination))
            return str(destination)

        finally:
            if temporary.exists():
                temporary.unlink()

    def _save_memory(self, report):
        if self.memory is None or report.get("status") != "success":
            return

        try:
            self.memory.create_project(
                name=report.get("project_name", "NASA Project"),
                path=report.get("project_path", ""),
                summary="Generated by NASA Development Pipeline " + self.VERSION
            )
            report["memory_saved"] = True

        except Exception as exc:
            report["memory_saved"] = False
            report["memory_error"] = str(exc)

    @staticmethod
    def _validate_staging_path(staging_path, workspace):
        if not isinstance(staging_path, str) or not staging_path:
            raise RuntimeError("Generator returned no staging path.")

        raw_stage = Path(staging_path)

        if raw_stage.is_symlink():
            raise RuntimeError("Staging directory cannot be a symbolic link.")

        stage = raw_stage.resolve()
        root = workspace.resolve()

        if stage.parent != root:
            raise RuntimeError("Staging directory must be directly inside workspace.")

        if not stage.name.startswith(".nasa_build_"):
            raise RuntimeError("Unexpected staging directory name.")

        if not stage.is_dir():
            raise RuntimeError("Staging directory does not exist.")

        return stage

    @staticmethod
    def _publish_staging(stage, final_dir):
        if final_dir.exists():
            raise FileExistsError(
                "Project already exists; refusing to overwrite: "
                + str(final_dir)
            )

        if final_dir.is_symlink():
            raise RuntimeError("Final project path cannot be a symbolic link.")

        # On Windows, os.rename refuses an existing destination directory.
        # The staging directory remains intact if publication fails.
        os.rename(str(stage), str(final_dir))

        return final_dir

    def _timed_call(self, report, operation, func, *args, **kwargs):
        started = time.perf_counter()
        status = "success"
        try:
            return func(*args, **kwargs)
        except Exception:
            status = "error"
            raise
        finally:
            elapsed = time.perf_counter() - started
            performance = report.setdefault("performance", {})
            performance.setdefault("stages", {})[operation] = round(elapsed, 6)
            try:
                self.performance_monitor.record(
                    "DevelopmentPipeline", operation, elapsed, status=status
                )
            except Exception as telemetry_error:
                performance.setdefault("telemetry_errors", []).append(
                    str(telemetry_error)
                )

    def run(
        self,
        description,
        workspace_root,
        project_type="application",
        constraints=None
    ):
        pipeline_started = time.perf_counter()
        report = {
            "pipeline_version": self.VERSION,
            "started_at": self._utc_timestamp(),
            "status": "failed",
            "stage": "initialization",
            "project_name": None,
            "project_path": None,
            "staging_path": None,
            "published": False,
            "analysis": None,
            "generation": None,
            "validation": None,
            "integration_validation": None,
            "test_execution": None,
            "quality_summary": None,
            "performance": {"stages": {}, "total_seconds": None},
            "repairs": [],
            "application_execution": False,
            "external_access": False
        }

        try:
            workspace = Path(workspace_root).expanduser().resolve()

            if not workspace.exists() or not workspace.is_dir():
                raise ValueError("Workspace directory must already exist.")

            # Stage 1: Analyze.
            report["stage"] = "analysis"

            analysis = self._timed_call(
                report, "analysis", self.analyzer.analyze,
                description,
                project_type=project_type,
                constraints=constraints
            )
            report["analysis"] = analysis

            if not isinstance(analysis, dict) or not analysis.get("success"):
                raise RuntimeError(
                    "Project analysis failed: "
                    + str(
                        analysis.get("error", "Invalid analysis result.")
                        if isinstance(analysis, dict)
                        else "Invalid analyzer response."
                    )
                )

            plan = analysis.get("plan")

            if not isinstance(plan, dict):
                raise RuntimeError("Analyzer returned no valid plan.")

            planned_files = plan.get("files")

            if not isinstance(planned_files, list) or not planned_files:
                raise RuntimeError("Plan contains no planned files.")

            project_name = CodeGenerator._project_slug(
                plan.get("project_name")
            )
            report["project_name"] = project_name

            final_dir = workspace / project_name

            if final_dir.exists():
                raise FileExistsError(
                    "Project already exists; refusing to overwrite: "
                    + str(final_dir)
                )

            # Stage 2: Generate without publication.
            report["stage"] = "generation"

            generation = self._timed_call(
                report, "generation", self.generator.generate,
                plan,
                str(workspace),
                publish=False
            )
            report["generation"] = generation

            if not isinstance(generation, dict) or not generation.get("success"):
                raise RuntimeError(
                    "Project generation failed: "
                    + str(
                        generation.get("error", "Invalid generator result.")
                        if isinstance(generation, dict)
                        else "Invalid generator response."
                    )
                )

            if generation.get("published") is not False:
                raise RuntimeError(
                    "Generator violated staging mode: project was published."
                )

            if generation.get("project_name") != project_name:
                raise RuntimeError("Generator project name does not match the plan.")

            stage = self._validate_staging_path(
                generation.get("staging_path"),
                workspace
            )

            report["staging_path"] = str(stage)

            if generation.get("project_path") != str(stage):
                raise RuntimeError("Generator staging path is inconsistent.")

            # Stage 3: Independent full-project QA.
            report["stage"] = "validation"

            validation = self._timed_call(
                report, "project_validation_initial",
                self.validator.validate, stage, planned_files
            )

            if not isinstance(validation, dict):
                raise RuntimeError("Validator returned invalid data.")

            if not isinstance(validation.get("issues", []), list):
                raise RuntimeError("Validator returned invalid issues.")

            report["validation"] = validation

            # Stage 4: Controlled repair.
            if not validation.get("valid"):
                report["stage"] = "repair"

                candidates = self._find_repair_candidates(
                    validation.get("issues", []),
                    planned_files,
                    stage
                )

                for relative_path in candidates[:self.max_repair_files]:
                    matching_issues = [
                        issue for issue in validation.get("issues", [])
                        if isinstance(issue, str)
                        and relative_path.casefold()
                        in issue.replace("\\", "/").casefold()
                    ]

                    repair = self._timed_call(
                        report, "repair:" + relative_path,
                        self.repair_engine.repair_file,
                        stage,
                        relative_path,
                        matching_issues,
                        planned_files=None
                    )

                    report["repairs"].append({
                        "path": relative_path,
                        "result": repair
                    })

                    if not isinstance(repair, dict) or not repair.get("success"):
                        if isinstance(repair, dict):
                            report["manual_recovery_backup"] = (
                                repair.get("manual_recovery_backup")
                                or repair.get("backup")
                            )
                            report["rollback_error"] = repair.get("rollback_error")

                            if repair.get("rollback_error"):
                                report["status"] = "needs_review"

                        raise RuntimeError("Repair failed for " + relative_path)

                    validation = self._timed_call(
                        report, "project_validation_after_repair",
                        self.validator.validate, stage, planned_files
                    )

                    if not isinstance(validation, dict):
                        raise RuntimeError("Validator returned invalid data.")

                    report["validation"] = validation

                    if validation.get("valid"):
                        break

            if not report["validation"].get("valid"):
                report["status"] = "needs_review"
                raise RuntimeError(
                    "Final project validation failed. Staging preserved for review."
                )

            # Stage 5: Static cross-module integration QA.
            report["stage"] = "integration_validation"
            integration = self._timed_call(
                report, "integration_validation",
                self.integration_validator.validate, stage, planned_files
            )
            if not isinstance(integration, dict) or not isinstance(integration.get("issues", []), list):
                raise RuntimeError("Integration validator returned invalid data.")
            report["integration_validation"] = integration
            if not integration.get("valid"):
                report["status"] = "needs_review"
                raise RuntimeError("Cross-module integration validation failed; staging preserved.")

            # Stage 6: Run planned unit tests only with explicit approval.
            report["stage"] = "test_execution"
            test_result = self._timed_call(
                report, "test_execution", self.test_runner.run,
                stage, planned_files, approved=self.test_execution_approved
            )
            if not isinstance(test_result, dict):
                raise RuntimeError("Test runner returned invalid data.")
            report["test_execution"] = test_result
            if test_result.get("status") not in ("passed", "skipped"):
                report["status"] = "needs_review"
                raise RuntimeError("Tests were not successfully completed; staging preserved.")
            report["quality_summary"] = {
                "project_validation": "passed",
                "integration_validation": "passed",
                "tests": test_result.get("status"),
                "test_execution_approved": self.test_execution_approved
            }

            # Stage 7: Publish only after QA passes.
            report["stage"] = "publication"

            published_dir = self._publish_staging(stage, final_dir)

            report["project_path"] = str(published_dir)
            report["staging_path"] = None
            report["published"] = True

            report["status"] = "success"
            report["stage"] = "completed"

            self._save_memory(report)

        except Exception as exc:
            if report["status"] != "needs_review":
                report["status"] = "failed"

            report["error"] = str(exc)
            report["error_type"] = type(exc).__name__

        finally:
            total_elapsed = time.perf_counter() - pipeline_started
            report["performance"]["total_seconds"] = round(total_elapsed, 6)
            try:
                self.performance_monitor.record(
                    "DevelopmentPipeline", "total", total_elapsed,
                    status=("success" if report.get("status") == "success" else "error")
                )
            except Exception as telemetry_error:
                report["performance"].setdefault("telemetry_errors", []).append(
                    str(telemetry_error)
                )
            report["finished_at"] = self._utc_timestamp()

            try:
                report["report_path"] = self._save_report(report)
            except Exception as exc:
                report["report_save_error"] = str(exc)

        return report