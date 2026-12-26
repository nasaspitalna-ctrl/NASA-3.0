import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
        return {"success": True, "response": self.response}


class RecordingValidator:
    def __init__(self, valid=True):
        self.valid = valid
        self.calls = []

    def validate(self, project_dir, planned_files):
        self.calls.append(planned_files)
        return {
            "valid": self.valid,
            "issues": [] if self.valid else ["Validation failure"],
            "checked_files": len(planned_files)
        }


class AutoRepairEngineV11Tests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.target = self.root / "main.py"
        self.original = "def calculate():\n    return 1\n"
        self.repaired = "def calculate():\n    return 2\n"
        self.target.write_text(self.original, encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def make_engine(self, validator=None, success=True):
        validator = validator or RecordingValidator()
        engine = AutoRepairEngine(
            client=FakeClient(self.repaired, success),
            validator=validator
        )
        return engine, validator

    def test_version_is_1_1(self):
        self.assertEqual(AutoRepairEngine.VERSION, "1.1")

    def test_successful_repair_creates_unique_backup(self):
        engine, _ = self.make_engine()

        first = engine.repair_file(
            self.root, "main.py", ["Incorrect result"]
        )

        self.assertTrue(first["success"])
        self.assertTrue(first["changed"])
        self.assertEqual(
            Path(first["backup"]).read_text(encoding="utf-8"),
            self.original
        )

        self.target.write_text(self.original, encoding="utf-8")

        second = engine.repair_file(
            self.root, "main.py", ["Incorrect result"]
        )

        self.assertTrue(second["success"])
        self.assertNotEqual(first["backup"], second["backup"])
        self.assertTrue(Path(first["backup"]).exists())
        self.assertTrue(Path(second["backup"]).exists())

    def test_validation_failure_rolls_back(self):
        engine, _ = self.make_engine(
            validator=RecordingValidator(valid=False)
        )

        result = engine.repair_file(
            self.root, "main.py", ["Issue"]
        )

        self.assertFalse(result["success"])
        self.assertTrue(result["rolled_back"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )
        self.assertTrue(
            Path(result.get("manual_recovery_backup", "")).exists()
            if result.get("manual_recovery_backup")
            else True
        )

    def test_write_exception_attempts_rollback(self):
        engine, _ = self.make_engine()

        with patch.object(
            AutoRepairEngine,
            "_atomic_write",
            side_effect=OSError("Simulated write failure")
        ):
            result = engine.repair_file(
                self.root, "main.py", ["Issue"]
            )

        self.assertFalse(result["success"])
        self.assertTrue(result["rolled_back"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )

    def test_symlink_is_rejected(self):
        outside = self.root / "outside.py"
        outside.write_text(self.original, encoding="utf-8")

        link = self.root / "linked.py"

        try:
            link.symlink_to(outside)
        except (OSError, NotImplementedError):
            self.skipTest("Symbolic links unavailable.")

        engine, _ = self.make_engine()

        result = engine.repair_file(
            self.root, "linked.py", ["Issue"]
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            outside.read_text(encoding="utf-8"),
            self.original
        )

    def test_full_project_validation_uses_planned_files(self):
        engine, validator = self.make_engine()

        planned = [
            {"path": "main.py"},
            {"path": "helper.py"}
        ]

        result = engine.repair_file(
            self.root,
            "main.py",
            ["Issue"],
            planned_files=planned
        )

        self.assertTrue(result["success"])
        self.assertEqual(validator.calls, [planned])

    def test_missing_repaired_file_in_plan_is_rejected(self):
        engine, _ = self.make_engine()

        result = engine.repair_file(
            self.root,
            "main.py",
            ["Issue"],
            planned_files=[{"path": "helper.py"}]
        )

        self.assertFalse(result["success"])
        self.assertTrue(result["rolled_back"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )

    def test_invalid_planned_files_rolls_back(self):
        engine, _ = self.make_engine()

        result = engine.repair_file(
            self.root,
            "main.py",
            ["Issue"],
            planned_files="not-a-list"
        )

        self.assertFalse(result["success"])
        self.assertTrue(result["rolled_back"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )

    def test_model_failure_preserves_original(self):
        engine, _ = self.make_engine(success=False)

        result = engine.repair_file(
            self.root, "main.py", ["Issue"]
        )

        self.assertFalse(result["success"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )


    def test_real_replacement_failure_restores_original(self):
        engine, _ = self.make_engine()

        real_write = AutoRepairEngine._atomic_write
        calls = {"count": 0}

        def write_then_fail_once(target, content):
            calls["count"] += 1
            real_write(target, content)

            if calls["count"] == 1:
                raise OSError("Failure after actual replacement")

        with patch.object(
            AutoRepairEngine,
            "_atomic_write",
            side_effect=write_then_fail_once
        ):
            result = engine.repair_file(
                self.root, "main.py", ["Issue"]
            )

        self.assertEqual(calls["count"], 1)
        self.assertFalse(result["success"])
        self.assertTrue(result["rolled_back"])
        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.original
        )
        self.assertTrue(Path(result["backup"]).exists())
    def test_failed_rollback_preserves_manual_recovery_backup(self):
        engine, _ = self.make_engine()

        real_write = AutoRepairEngine._atomic_write

        def replace_then_fail(target, content):
            real_write(target, content)
            raise OSError("Failure after actual replacement")

        with patch.object(
            AutoRepairEngine,
            "_atomic_write",
            side_effect=replace_then_fail
        ), patch.object(
            AutoRepairEngine,
            "_atomic_restore",
            side_effect=OSError("Simulated restore failure")
        ):
            result = engine.repair_file(
                self.root, "main.py", ["Issue"]
            )

        self.assertFalse(result["success"])
        self.assertFalse(result["rolled_back"])
        self.assertIn("rollback_error", result)
        self.assertIn("manual_recovery_backup", result)

        backup = Path(result["manual_recovery_backup"])
        self.assertTrue(backup.exists())
        self.assertEqual(
            backup.read_text(encoding="utf-8"),
            self.original
        )

        self.assertEqual(
            self.target.read_text(encoding="utf-8"),
            self.repaired
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)