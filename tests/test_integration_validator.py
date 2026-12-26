import tempfile
import unittest
from pathlib import Path

from quality.integration_validator import IntegrationValidator


class IntegrationValidatorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, source):
        target = self.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source, encoding="utf-8")

    def validate(self, *files):
        return IntegrationValidator().validate(
            self.root, [{"path": item} for item in files]
        )

    def test_valid_imported_function(self):
        self.write("math_ops.py", "def add(a, b): return a + b\n")
        self.write("main.py", "from math_ops import add\nprint(add(1, 2))\n")
        self.assertTrue(self.validate("math_ops.py", "main.py")["valid"])

    def test_missing_imported_symbol_rejected(self):
        self.write("calculator.py", "def add(a, b): return a + b\n")
        self.write("main.py", "from calculator import Calculator\n")
        result = self.validate("calculator.py", "main.py")
        self.assertFalse(result["valid"])
        self.assertTrue(any("Missing imported symbol" in x for x in result["issues"]))

    def test_unknown_instance_method_rejected(self):
        self.write("calculator.py", "class Calculator:\n    def add(self, a, b): return a+b\n")
        self.write("main.py", "from calculator import Calculator\nc = Calculator()\nc.calculate(1, 2)\n")
        result = self.validate("calculator.py", "main.py")
        self.assertFalse(result["valid"])
        self.assertTrue(any("Unknown method" in x for x in result["issues"]))

    def test_syntax_error_rejected(self):
        self.write("main.py", "def broken(:\n")
        self.assertFalse(self.validate("main.py")["valid"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
