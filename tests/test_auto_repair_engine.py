import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from quality.auto_repair_engine import AutoRepairEngine


class FakeClient:
    def __init__(self, response=None, success=True):
        self.response = response
        self.success = success

    def chat(self, message, system=None, history=None):
        if not self.success:
            return {"success": False, "error": "Simulated failure"}

        return {
            "success": True,
            "response": self.response
        }


class FakeValidator:
    def __init__(self, valid=True):
        self.valid = valid

    def validate(self, project_dir, planned_files):
        return {
            "valid": self.valid,
            "issues": [] if self.valid else ["Simulated validation failure"]
        }


class AutoRepairEngineTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.target = self.root / "main.py"
        self.original = "def calculate():\n    return 1\n"
        self.target.write_text(self.original, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def engine(self, response=None, success=True, valid=True):
        return AutoRepairEngine(
            client=FakeClient(response, success),
            validator=FakeValidator(valid)
        )

    def test_successful_repair_creates_backup(self):
        repaired = "def calculate():\n    return 2\n"
        engine = self.engine(repaired)

        result = engine.repair_file(
            self.root, "main.py", ["Incorrect return value"]
        )

        self.assertTrue(result["success"])
        self.assertTrue(result["changed"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"), repaired
        )
        self.assertEqual(
            Path(result["backup"]).read_text(encoding="utf-8"),
            self.original
        )

    def test_failed_validation_rolls_back(self):
        repaired = "def calculate():\n    return 2\n"
        engine = self.engine(repaired, valid=False)

        result = engine.repair_file(
            self.root, "main.py", ["Test issue"]
        )

        self.assertFalse(result["success"])
        self.assertTrue(result["rolled_back"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )

    def test_path_traversal_rejected(self):
        engine = self.engine("def calculate():\n    return 2\n")

        result = engine.repair_file(
            self.root, "../outside.py", ["Test issue"]
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )

    def test_model_failure_preserves_original(self):
        engine = self.engine(success=False)

        result = engine.repair_file(
            self.root, "main.py", ["Test issue"]
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )

    def test_invalid_python_repair_rejected(self):
        engine = self.engine("def broken(:\n    pass\n")

        result = engine.repair_file(
            self.root, "main.py", ["Syntax error"]
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )

    def test_empty_issues_rejected(self):
        engine = self.engine("def calculate():\n    return 2\n")

        result = engine.repair_file(
            self.root, "main.py", []
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)