import json
import tempfile
import unittest
from pathlib import Path

from development.development_pipeline import DevelopmentPipeline


class FakeAnalyzer:
    def __init__(self, success=True):
        self.success = success

    def analyze(self, description, project_type="application", constraints=None):
        if not self.success:
            return {"success": False, "error": "Simulated analysis failure"}

        return {
            "success": True,
            "plan": {
                "project_name": "TestProject",
                "files": [
                    {"path": "main.py", "purpose": "Application entry point"}
                ]
            }
        }


class FakeGenerator:
    def __init__(self, success=True):
        self.success = success
        self.publish_arguments = []

    def generate(self, plan, workspace_root, publish=True):
        self.publish_arguments.append(publish)

        if not self.success:
            return {"success": False, "error": "Simulated generation failure"}

        stage = Path(tempfile.mkdtemp(
            prefix=".nasa_build_",
            dir=workspace_root
        ))
        (stage / "main.py").write_text("print('test')\n", encoding="utf-8")

        return {
            "success": True,
            "project_name": "TestProject",
            "project_path": str(stage),
            "staging_path": str(stage),
            "published": False,
            "generated_files": ["main.py"],
            "file_count": 1
        }


class FakeValidator:
    def __init__(self, results=None):
        self.results = list(results or [{"valid": True, "issues": []}])
        self.calls = 0

    def validate(self, project_dir, planned_files):
        self.calls += 1

        if len(self.results) > 1:
            return self.results.pop(0)

        return self.results[0]


class FakeRepairEngine:
    def __init__(self, success=True):
        self.success = success
        self.calls = []

    def repair_file(self, project_dir, relative_path, issues, planned_files=None):
        self.calls.append({
            "path": relative_path,
            "issues": issues,
            "planned_files": planned_files
        })

        if not self.success:
            return {
                "success": False,
                "error": "Simulated repair failure",
                "rolled_back": True
            }

        return {
            "success": True,
            "changed": True,
            "backup": "fake-backup.py",
            "rolled_back": False
        }


class DevelopmentPipelineTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = self.root / "workspace"
        self.workspace.mkdir()
        self.reports = self.root / "reports"
        self.reports.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def make_pipeline(
        self,
        analyzer=None,
        generator=None,
        validator=None,
        repair=None,
        max_repair_files=2
    ):
        return DevelopmentPipeline(
            analyzer=analyzer or FakeAnalyzer(),
            generator=generator or FakeGenerator(),
            validator=validator or FakeValidator(),
            repair_engine=repair or FakeRepairEngine(),
            report_dir=self.reports,
            max_repair_files=max_repair_files
        )

    def run_pipeline(self, pipeline):
        return pipeline.run("Create a test application", str(self.workspace))

    def test_successful_pipeline_publishes_after_validation(self):
        validator = FakeValidator([{"valid": True, "issues": []}])
        generator = FakeGenerator()
        pipeline = self.make_pipeline(generator=generator, validator=validator)

        result = self.run_pipeline(pipeline)

        final = self.workspace / "TestProject"

        self.assertEqual(result["status"], "success")
        self.assertEqual(result["stage"], "completed")
        self.assertTrue(final.is_dir())
        self.assertTrue((final / "main.py").is_file())
        self.assertTrue(result["published"])
        self.assertIsNone(result["staging_path"])
        self.assertEqual(generator.publish_arguments, [False])
        self.assertFalse(result["application_execution"])

    def test_analysis_failure_stops_pipeline(self):
        pipeline = self.make_pipeline(analyzer=FakeAnalyzer(success=False))
        result = self.run_pipeline(pipeline)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["stage"], "analysis")
        self.assertIsNone(result["generation"])

    def test_generation_failure_stops_pipeline(self):
        pipeline = self.make_pipeline(generator=FakeGenerator(success=False))
        result = self.run_pipeline(pipeline)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["stage"], "generation")
        self.assertFalse((self.workspace / "TestProject").exists())

    def test_repair_then_final_validation_success(self):
        validator = FakeValidator([
            {
                "valid": False,
                "issues": ["Python syntax error in main.py at line 1"]
            },
            {"valid": True, "issues": []}
        ])
        repair = FakeRepairEngine()
        pipeline = self.make_pipeline(validator=validator, repair=repair)

        result = self.run_pipeline(pipeline)

        self.assertEqual(result["status"], "success")
        self.assertEqual(len(repair.calls), 1)
        self.assertEqual(repair.calls[0]["path"], "main.py")
        self.assertIsNone(repair.calls[0]["planned_files"])
        self.assertTrue((self.workspace / "TestProject").is_dir())

    def test_repair_failure_does_not_publish(self):
        validator = FakeValidator([
            {
                "valid": False,
                "issues": ["Python syntax error in main.py at line 1"]
            }
        ])
        repair = FakeRepairEngine(success=False)
        pipeline = self.make_pipeline(validator=validator, repair=repair)

        result = self.run_pipeline(pipeline)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["stage"], "repair")
        self.assertFalse((self.workspace / "TestProject").exists())
        self.assertTrue(Path(result["staging_path"]).is_dir())

    def test_unidentified_issue_preserves_staging(self):
        validator = FakeValidator([
            {
                "valid": False,
                "issues": ["Project validation failed for an unknown reason"]
            }
        ])
        repair = FakeRepairEngine()
        pipeline = self.make_pipeline(validator=validator, repair=repair)

        result = self.run_pipeline(pipeline)

        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(len(repair.calls), 0)
        self.assertFalse((self.workspace / "TestProject").exists())
        self.assertTrue(Path(result["staging_path"]).is_dir())

    def test_missing_file_is_not_sent_to_repair(self):
        validator = FakeValidator([
            {
                "valid": False,
                "issues": ["Missing planned file: main.py"]
            }
        ])
        repair = FakeRepairEngine()
        pipeline = self.make_pipeline(validator=validator, repair=repair)

        result = self.run_pipeline(pipeline)

        self.assertEqual(result["status"], "needs_review")
        self.assertEqual(len(repair.calls), 0)
        self.assertFalse((self.workspace / "TestProject").exists())

    def test_repair_limit_is_enforced(self):
        with self.assertRaises(ValueError):
            self.make_pipeline(max_repair_files=3)

    def test_report_contains_final_status(self):
        pipeline = self.make_pipeline()
        result = self.run_pipeline(pipeline)

        saved = json.loads(
            Path(result["report_path"]).read_text(encoding="utf-8")
        )

        self.assertEqual(saved["status"], "success")
        self.assertEqual(saved["pipeline_version"], "1.2")
        self.assertTrue(saved["published"])

    def test_invalid_workspace_is_rejected(self):
        pipeline = self.make_pipeline()
        result = pipeline.run(
            "Create a test application",
            str(self.root / "missing_workspace")
        )

        self.assertEqual(result["status"], "failed")
        self.assertEqual(result["stage"], "initialization")

    def test_existing_final_project_is_not_overwritten(self):
        final = self.workspace / "TestProject"
        final.mkdir()
        marker = final / "keep.txt"
        marker.write_text("preserve", encoding="utf-8")

        generator = FakeGenerator()
        pipeline = self.make_pipeline(generator=generator)
        result = self.run_pipeline(pipeline)

        self.assertEqual(result["status"], "failed")
        self.assertEqual(marker.read_text(encoding="utf-8"), "preserve")
        self.assertEqual(list(self.workspace.iterdir()), [final])

    def test_invalid_generator_publication_flag_is_rejected(self):
        class BadGenerator(FakeGenerator):
            def generate(self, plan, workspace_root, publish=True):
                return {
                    "success": True,
                    "project_name": "TestProject",
                    "project_path": str(self.workspace / "TestProject"),
                    "staging_path": str(self.workspace / "TestProject"),
                    "published": True
                }

        pipeline = self.make_pipeline(generator=BadGenerator())
        result = self.run_pipeline(pipeline)

        self.assertEqual(result["status"], "failed")
        self.assertFalse((self.workspace / "TestProject").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)