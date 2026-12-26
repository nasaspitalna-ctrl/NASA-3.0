import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from development.code_generator import CodeGenerator


class FakeClient:
    def __init__(self, fail_on_call=None):
        self.calls = 0
        self.fail_on_call = fail_on_call

    def chat(self, message, system=None, history=None):
        self.calls += 1

        if self.calls == self.fail_on_call:
            return {
                "success": False,
                "error": "Simulated model failure"
            }

        return {
            "success": True,
            "model": "fake-model",
            "response": "# Generated test content\n"
        }


def make_plan(files=None):
    return {
        "project_name": "TestCalculator",
        "summary": "A test calculator.",
        "requirements": ["Perform arithmetic"],
        "features": ["Basic calculations"],
        "tech_stack": {
            "language": "Python",
            "framework": "Standard Library",
            "database": "None"
        },
        "files": files or [
            {"path": "main.py", "purpose": "Application entry point"},
            {"path": "tests/test_main.py", "purpose": "Unit tests"}
        ],
        "milestones": ["Implement and test"],
        "assumptions": [],
        "risks": []
    }


class CodeGeneratorTests(unittest.TestCase):

    def test_successful_multi_file_generation(self):
        with tempfile.TemporaryDirectory() as temp:
            client = FakeClient()
            generator = CodeGenerator(client=client)

            result = generator.generate(make_plan(), temp)

            self.assertTrue(result["success"])
            self.assertEqual(result["file_count"], 2)
            self.assertTrue(
                (Path(temp) / "TestCalculator" / "main.py").is_file()
            )
            self.assertTrue(
                (Path(temp) / "TestCalculator" / "tests" / "test_main.py").is_file()
            )
            self.assertFalse(result["application_execution"])

    def test_existing_project_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp) / "TestCalculator"
            project.mkdir()
            marker = project / "keep.txt"
            marker.write_text("preserve", encoding="utf-8")

            generator = CodeGenerator(client=FakeClient())
            result = generator.generate(make_plan(), temp)

            self.assertFalse(result["success"])
            self.assertEqual(marker.read_text(encoding="utf-8"), "preserve")

    def test_path_traversal_rejected(self):
        plan = make_plan([
            {"path": "../outside.py", "purpose": "Unsafe path"}
        ])

        generator = CodeGenerator(client=FakeClient())

        with self.assertRaises(ValueError):
            generator.validate_plan(plan)

    def test_absolute_path_rejected(self):
        plan = make_plan([
            {"path": "C:/outside.py", "purpose": "Unsafe path"}
        ])

        generator = CodeGenerator(client=FakeClient())

        with self.assertRaises(ValueError):
            generator.validate_plan(plan)

    def test_failed_generation_does_not_publish_partial_project(self):
        with tempfile.TemporaryDirectory() as temp:
            client = FakeClient(fail_on_call=2)
            generator = CodeGenerator(client=client)

            result = generator.generate(make_plan(), temp)

            self.assertFalse(result["success"])
            self.assertFalse((Path(temp) / "TestCalculator").exists())

            remaining = list(Path(temp).iterdir())
            self.assertEqual(remaining, [])

    def test_file_directory_conflict_rejected(self):
        plan = make_plan([
            {"path": "src", "purpose": "A file"},
            {"path": "src/main.py", "purpose": "A nested file"}
        ])

        generator = CodeGenerator(client=FakeClient())

        with self.assertRaises(ValueError):
            generator.validate_plan(plan)

    def test_duplicate_paths_rejected(self):
        plan = make_plan([
            {"path": "main.py", "purpose": "First"},
            {"path": "MAIN.py", "purpose": "Duplicate"}
        ])

        generator = CodeGenerator(client=FakeClient())

        with self.assertRaises(ValueError):
            generator.validate_plan(plan)


if __name__ == "__main__":
    unittest.main(verbosity=2)