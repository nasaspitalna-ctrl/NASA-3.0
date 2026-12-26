import tempfile
import unittest
from pathlib import Path

from development.code_generator import CodeGenerator


class FakeClient:
    def __init__(self, fail=False):
        self.fail = fail

    def chat(self, message, system=None, history=None):
        if self.fail:
            return {"success": False, "error": "Simulated failure"}

        return {
            "success": True,
            "response": "def main():\n    return 'NASA'\n"
        }


def make_plan():
    return {
        "project_name": "StagingTest",
        "summary": "Staging test project",
        "requirements": ["Generate Python file"],
        "features": ["Basic entry point"],
        "tech_stack": {
            "language": "Python",
            "framework": "Standard Library",
            "database": "None"
        },
        "files": [
            {"path": "main.py", "purpose": "Application entry point"}
        ]
    }


class CodeGeneratorStagingTests(unittest.TestCase):

    def test_staging_mode_does_not_publish(self):
        with tempfile.TemporaryDirectory() as temp:
            generator = CodeGenerator(client=FakeClient())

            result = generator.generate(
                make_plan(), temp, publish=False
            )

            self.assertTrue(result["success"])
            self.assertFalse(result["published"])
            self.assertIsNotNone(result["staging_path"])

            staging = Path(result["staging_path"])
            final = Path(temp) / "StagingTest"

            self.assertTrue(staging.is_dir())
            self.assertTrue((staging / "main.py").is_file())
            self.assertFalse(final.exists())
            self.assertEqual(result["project_path"], str(staging))

    def test_default_mode_still_publishes(self):
        with tempfile.TemporaryDirectory() as temp:
            generator = CodeGenerator(client=FakeClient())

            result = generator.generate(make_plan(), temp)

            self.assertTrue(result["success"])
            self.assertTrue(result["published"])
            self.assertIsNone(result["staging_path"])

            final = Path(temp) / "StagingTest"

            self.assertTrue(final.is_dir())
            self.assertTrue((final / "main.py").is_file())
            self.assertEqual(result["project_path"], str(final))

    def test_staging_failure_cleans_temporary_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            generator = CodeGenerator(client=FakeClient(fail=True))

            result = generator.generate(
                make_plan(), temp, publish=False
            )

            self.assertFalse(result["success"])
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_invalid_publish_argument_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            generator = CodeGenerator(client=FakeClient())

            result = generator.generate(
                make_plan(), temp, publish="false"
            )

            self.assertFalse(result["success"])
            self.assertEqual(result["error_type"], "ValueError")
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_staging_does_not_overwrite_existing_project(self):
        with tempfile.TemporaryDirectory() as temp:
            final = Path(temp) / "StagingTest"
            final.mkdir()
            marker = final / "keep.txt"
            marker.write_text("preserve", encoding="utf-8")

            generator = CodeGenerator(client=FakeClient())

            result = generator.generate(
                make_plan(), temp, publish=False
            )

            self.assertFalse(result["success"])
            self.assertEqual(marker.read_text(encoding="utf-8"), "preserve")
            self.assertEqual(list(Path(temp).iterdir()), [final])


if __name__ == "__main__":
    unittest.main(verbosity=2)