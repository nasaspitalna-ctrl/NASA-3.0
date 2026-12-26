import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from quality.project_validator import ProjectValidator


class ProjectValidatorTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.validator = ProjectValidator()

    def tearDown(self):
        self.temp.cleanup()

    def write(self, relative, content):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_valid_python_project(self):
        self.write("calculator/__init__.py", "")
        self.write("calculator/core.py", "def add(a, b):\n    return a + b\n")
        self.write("main.py", "from calculator.core import add\n")

        result = self.validator.validate(
            self.root,
            [
                {"path": "calculator/__init__.py"},
                {"path": "calculator/core.py"},
                {"path": "main.py"}
            ]
        )

        self.assertTrue(result["valid"], result["issues"])
        self.assertEqual(result["checked_files"], 3)

    def test_python_syntax_error(self):
        self.write("main.py", "def broken(:\n    pass\n")

        result = self.validator.validate(
            self.root, [{"path": "main.py"}]
        )

        self.assertFalse(result["valid"])
        self.assertTrue(
            any("syntax error" in issue.lower() for issue in result["issues"])
        )

    def test_empty_file_rejected(self):
        self.write("main.py", "   \n")

        result = self.validator.validate(
            self.root, [{"path": "main.py"}]
        )

        self.assertFalse(result["valid"])
        self.assertTrue(
            any("empty file" in issue.lower() for issue in result["issues"])
        )

    def test_missing_file_rejected(self):
        result = self.validator.validate(
            self.root, [{"path": "missing.py"}]
        )

        self.assertFalse(result["valid"])
        self.assertTrue(
            any("missing planned file" in issue.lower()
                for issue in result["issues"])
        )

    def test_unresolved_project_import_rejected(self):
        self.write("calculator/__init__.py", "")
        self.write("main.py", "from calculator.missing import calculate\n")

        result = self.validator.validate(
            self.root,
            [
                {"path": "calculator/__init__.py"},
                {"path": "main.py"}
            ]
        )

        self.assertFalse(result["valid"])
        self.assertTrue(
            any("unresolved project import" in issue.lower()
                for issue in result["issues"])
        )

    def test_standard_library_import_allowed(self):
        self.write("main.py", "import json\nfrom pathlib import Path\n")

        result = self.validator.validate(
            self.root, [{"path": "main.py"}]
        )

        self.assertTrue(result["valid"], result["issues"])


if __name__ == "__main__":
    unittest.main(verbosity=2)