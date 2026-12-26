import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from development.project_analyzer import ProjectAnalyzer


class FakeClient:
    def __init__(self, response=None):
        self.response = response

    def chat(self, message, system=None, history=None):
        return {
            "success": True,
            "model": "test-model",
            "response": self.response
        }


def valid_plan():
    return {
        "project_name": "Task Manager",
        "summary": "A local task management application.",
        "requirements": ["Create tasks", "List tasks"],
        "features": ["Task creation", "Task storage"],
        "tech_stack": {
            "language": "Python",
            "framework": "Tkinter",
            "database": "SQLite"
        },
        "files": [
            {"path": "main.py", "purpose": "Application entry point"},
            {"path": "storage.py", "purpose": "Data storage"}
        ],
        "milestones": ["Architecture", "Implementation", "Testing"],
        "assumptions": ["Single user application"],
        "risks": ["Data corruption must be handled"]
    }


class ProjectAnalyzerTests(unittest.TestCase):

    def test_valid_plan(self):
        analyzer = ProjectAnalyzer()
        plan = analyzer.validate_plan(valid_plan())
        self.assertEqual(plan["project_name"], "Task Manager")
        self.assertEqual(len(plan["files"]), 2)

    def test_json_extraction(self):
        import json
        raw = json.dumps(valid_plan())
        result = ProjectAnalyzer._extract_json("Result:\n" + raw)
        self.assertEqual(result["project_name"], "Task Manager")

    def test_markdown_json_extraction(self):
        import json
        raw = "```json\n" + json.dumps(valid_plan()) + "\n```"
        result = ProjectAnalyzer._extract_json(raw)
        self.assertEqual(result["project_name"], "Task Manager")

    def test_invalid_json(self):
        with self.assertRaises(ValueError):
            ProjectAnalyzer._extract_json("{invalid json")

    def test_path_traversal_rejected(self):
        with self.assertRaises(ValueError):
            ProjectAnalyzer._validate_relative_path("../outside.py")

    def test_absolute_path_rejected(self):
        with self.assertRaises(ValueError):
            ProjectAnalyzer._validate_relative_path("C:\\outside.py")

    def test_duplicate_paths_rejected(self):
        data = valid_plan()
        data["files"].append({
            "path": "MAIN.py",
            "purpose": "Duplicate"
        })
        with self.assertRaises(ValueError):
            ProjectAnalyzer().validate_plan(data)

    def test_too_many_files_rejected(self):
        data = valid_plan()
        data["files"] = [
            {"path": "file_" + str(i) + ".py", "purpose": "Test"}
            for i in range(41)
        ]
        with self.assertRaises(ValueError):
            ProjectAnalyzer().validate_plan(data)

    def test_empty_description_rejected(self):
        result = ProjectAnalyzer().analyze("")
        self.assertFalse(result["success"])

    def test_description_limit(self):
        result = ProjectAnalyzer().analyze("x" * 12001)
        self.assertFalse(result["success"])

    def test_full_analysis_with_fake_client(self):
        import json
        client = FakeClient(json.dumps(valid_plan()))
        result = ProjectAnalyzer(client).analyze(
            "Create a desktop task manager"
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["plan"]["project_name"], "Task Manager")


if __name__ == "__main__":
    unittest.main()