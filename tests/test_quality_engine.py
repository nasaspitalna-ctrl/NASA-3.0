import tempfile
import unittest
from pathlib import Path

from quality.quality_engine import QualityEngine


class FakeValidator:
    def __init__(self, valid=True, exception=None):
        self.valid = valid
        self.exception = exception

    def validate(self, project_dir, planned_files):
        if self.exception:
            raise self.exception

        return {
            "valid": self.valid,
            "issues": [] if self.valid else ["Test issue"],
        }


class QualityEngineTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.project = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def make_engine(self, project_valid=True, integration_valid=True):
        return QualityEngine(
            project_validator=FakeValidator(project_valid),
            integration_validator=FakeValidator(integration_valid),
        )

    def test_successful_validation(self):
        engine = self.make_engine()
        result = engine.run(self.project, [])

        self.assertEqual(result["status"], "QUALITY_PASSED_WITH_SKIPPED_STAGES")
        self.assertTrue(result["success"])
        self.assertEqual(result["summary"]["passed"], 2)

    def test_project_validation_failure(self):
        engine = self.make_engine(project_valid=False)
        result = engine.run(self.project, [])

        self.assertEqual(result["status"], "QUALITY_FAILED")
        self.assertEqual(result["summary"]["failed"], 1)

    def test_integration_validation_failure(self):
        engine = self.make_engine(integration_valid=False)
        result = engine.run(self.project, [])

        self.assertEqual(result["status"], "QUALITY_FAILED")
        self.assertEqual(result["summary"]["failed"], 1)

    def test_validator_exception(self):
        engine = QualityEngine(
            project_validator=FakeValidator(exception=RuntimeError("test error")),
            integration_validator=FakeValidator(),
        )
        result = engine.run(self.project, [])

        self.assertEqual(result["status"], "QUALITY_ERROR")
        self.assertEqual(result["summary"]["errors"], 1)

    def test_missing_project_directory(self):
        missing = self.project / "missing"
        result = self.make_engine().run(missing, [])

        self.assertEqual(result["status"], "FAIL")
        self.assertFalse(result["success"])

    def test_invalid_planned_files(self):
        result = self.make_engine().run(self.project, "invalid")

        self.assertEqual(result["status"], "ERROR")
        self.assertFalse(result["success"])

    def test_test_execution_is_skipped(self):
        result = self.make_engine().run(self.project, [])

        test_stage = next(
            stage for stage in result["stages"]
            if stage["name"] == "test_execution"
        )

        self.assertEqual(test_stage["status"], "SKIPPED")

    def test_summary_counts(self):
        result = self.make_engine(project_valid=False).run(self.project, [])

        self.assertEqual(result["summary"]["total"], 3)
        self.assertEqual(result["summary"]["passed"], 1)
        self.assertEqual(result["summary"]["failed"], 1)
        self.assertEqual(result["summary"]["skipped"], 1)

    def test_invalid_validator_result(self):
        engine = QualityEngine(
            project_validator=FakeValidator(),
            integration_validator=FakeValidator(),
        )

        engine.project_validator.validate = lambda *args: {"valid": "yes"}
        result = engine.run(self.project, [])

        self.assertEqual(result["status"], "QUALITY_ERROR")


if __name__ == "__main__":
    unittest.main()