import tempfile
import unittest
from pathlib import Path

from quality.test_runner import TestRunner


class TestRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_no_tests_is_skipped(self):
        result = TestRunner().run(self.root, [{"path": "main.py"}])
        self.assertEqual(result["status"], "skipped")

    def test_requires_explicit_approval(self):
        (self.root / "test_demo.py").write_text(
            "import unittest\nclass T(unittest.TestCase): pass\n",
            encoding="utf-8"
        )
        result = TestRunner().run(
            self.root, [{"path": "test_demo.py"}], approved=False
        )
        self.assertEqual(result["status"], "approval_required")

    def test_approved_tests_run(self):
        (self.root / "test_demo.py").write_text(
            "import unittest\nclass T(unittest.TestCase):\n"
            "    def test_ok(self): self.assertEqual(2 + 2, 4)\n",
            encoding="utf-8"
        )
        result = TestRunner(timeout=30).run(
            self.root, [{"path": "test_demo.py"}], approved=True
        )
        self.assertEqual(result["status"], "passed", result)
        self.assertEqual(result["return_code"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
