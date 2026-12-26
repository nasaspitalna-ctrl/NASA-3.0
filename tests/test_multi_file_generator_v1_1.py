import json
import tempfile
import unittest
import uuid

from pathlib import Path

from development.multi_file_generator import MultiFileCodeGenerator


class FakeClient:
    def __init__(self):
        self.calls = {}

    def chat(self, message, system=None, history=None):
        data = json.loads(message)
        path = data["current_file"]["path"]

        self.calls[path] = self.calls.get(path, 0) + 1

        if path == "src/a.py" and self.calls[path] == 1:
            return {
                "success": False,
                "error": "Simulated temporary failure"
            }

        return {
            "success": True,
            "model": "fake-test-model",
            "response": "print('NASA test')"
        }


class MultiFileGeneratorRecoveryTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.workspace = Path(self.temp.name)
        self.project_id = str(uuid.uuid4())
        self.project_root = self.workspace / self.project_id
        self.project_root.mkdir()

        self.plan_path = self.project_root / "project_plan.json"

        plan = {
            "architecture": {
                "project_name": "Recovery Test",
                "description": "Test project",
                "technologies": ["Python"],
                "architecture": "Test architecture",
                "files": [
                    {"path": "src/a.py", "purpose": "First file"},
                    {"path": "src/b.py", "purpose": "Second file"}
                ]
            }
        }

        self.plan_path.write_text(
            json.dumps(plan),
            encoding="utf-8"
        )

        self.client = FakeClient()
        self.generator = MultiFileCodeGenerator(
            client=self.client,
            max_retries=1
        )

        self.generator._load_plan = lambda path: (
            plan,
            plan["architecture"]["files"],
            self.project_root
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_retry_and_continue(self):
        result = self.generator.generate_project(self.plan_path)

        self.assertEqual(self.client.calls["src/a.py"], 2)
        self.assertEqual(self.client.calls["src/b.py"], 1)
        self.assertEqual(result["generated"], 2)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(result["status"], "completed")

        print("RETRY AFTER FAILURE: PASS")
        print("CONTINUE NEXT FILE: PASS")
        print("MANIFEST COMPLETED: PASS")

    def test_resume_skips_existing_files(self):
        self.generator.generate_project(self.plan_path)

        previous_calls = dict(self.client.calls)

        result = self.generator.generate_project(self.plan_path)

        self.assertEqual(self.client.calls, previous_calls)
        self.assertEqual(result["generated"], 0)
        self.assertEqual(result["skipped"], 2)
        self.assertEqual(result["status"], "completed")

        print("RESUME WITHOUT REGENERATION: PASS")
        print("EXISTING FILES PRESERVED: PASS")


if __name__ == "__main__":
    unittest.main(verbosity=2)