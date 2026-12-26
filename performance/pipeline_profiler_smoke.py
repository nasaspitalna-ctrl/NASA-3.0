import json
import tempfile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from development.development_pipeline import DevelopmentPipeline
from performance.performance_monitor import PerformanceMonitor


class FakeAnalyzer:
    def analyze(self, description, project_type="application", constraints=None):
        return {
            "success": True,
            "plan": {
                "project_name": "ProfilerSmokeTest",
                "files": [{"path": "main.py"}]
            }
        }


class FakeGenerator:
    def generate(self, plan, workspace_root, publish=True):
        if publish is not False:
            return {"success": False, "error": "Expected staging mode"}

        staging = Path(tempfile.mkdtemp(
            prefix=".nasa_build_",
            dir=workspace_root
        ))

        (staging / "main.py").write_text(
            "def main():\n    return 'NASA profiler smoke test'\n",
            encoding="utf-8"
        )

        return {
            "success": True,
            "project_name": plan["project_name"],
            "staging_path": str(staging),
            "project_path": str(staging),
            "published": False,
            "generated_files": ["main.py"]
        }


class FakeValidator:
    def validate(self, project_dir, planned_files):
        return {
            "valid": True,
            "issues": [],
            "checked_files": len(planned_files)
        }


class FakeIntegrationValidator:
    def validate(self, project_dir, planned_files):
        return {
            "valid": True,
            "issues": [],
            "warnings": [],
            "checked_modules": 1
        }


class FakeTestRunner:
    def run(self, project_dir, planned_files, approved=False):
        return {
            "status": "skipped",
            "success": False,
            "tests_found": 0
        }


def main():
    root = Path(__file__).resolve().parents[1]
    report_dir = root / "logs" / "profiler_smoke_reports"
    monitor_path = root / "logs" / "performance" / "smoke_timings.jsonl"

    monitor = PerformanceMonitor(log_path=monitor_path)

    with tempfile.TemporaryDirectory(prefix="nasa_profiler_") as temp:
        workspace = Path(temp) / "workspace"
        workspace.mkdir()

        pipeline = DevelopmentPipeline(
            analyzer=FakeAnalyzer(),
            generator=FakeGenerator(),
            validator=FakeValidator(),
            integration_validator=FakeIntegrationValidator(),
            test_runner=FakeTestRunner(),
            test_execution_approved=False,
            performance_monitor=monitor,
            report_dir=report_dir
        )

        result = pipeline.run(
            description="Create a harmless profiler smoke-test project.",
            workspace_root=str(workspace)
        )

        print("\n=== PIPELINE RESULT ===")
        print("Status:", result.get("status"))
        print("Published:", result.get("published"))
        print("Project:", result.get("project_name"))
        print("Performance:", json.dumps(
            result.get("performance"),
            indent=2
        ))

        report_path = result.get("report_path")
        print("Report path:", report_path)

        assert result.get("status") == "success", result
        assert result.get("published") is True, result

        performance = result.get("performance", {})
        stages = performance.get("stages", {})

        assert stages, "No performance stages recorded."
        assert isinstance(performance.get("total_seconds"), (int, float))

        saved_report = Path(report_path)
        assert saved_report.is_file(), "Pipeline report was not saved."

        saved_data = json.loads(saved_report.read_text(encoding="utf-8"))
        assert saved_data["performance"]["stages"]
        assert saved_data["performance"]["total_seconds"] is not None

        print("\n=== PROFILER SMOKE TEST ===")
        print("Stages recorded:", len(stages))
        print("Total seconds:", performance["total_seconds"])
        print("Report saved: PASS")
        print("PIPELINE PROFILER SMOKE TEST: PASS")


if __name__ == "__main__":
    main()
