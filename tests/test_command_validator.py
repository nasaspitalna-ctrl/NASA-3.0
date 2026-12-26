import unittest

from execution.command_validator import CommandValidator


class CommandValidatorTests(unittest.TestCase):

    def setUp(self):
        self.validator = CommandValidator()

    def test_allowed_commands(self):
        commands = [
            "Get-Date",
            "Get-Location",
            "Get-Process",
            "Get-Service",
            "Get-Culture",
            "Get-ComputerInfo",
        ]

        for command in commands:
            with self.subTest(command=command):
                result = self.validator.validate(command)
                self.assertTrue(result["valid"])
                self.assertTrue(result["approved"])
                self.assertEqual(result["command"], command)

    def test_unknown_command_rejected(self):
        result = self.validator.validate("Invoke-Expression")
        self.assertFalse(result["valid"])

    def test_file_deletion_rejected(self):
        result = self.validator.validate("Remove-Item")
        self.assertFalse(result["valid"])

    def test_arguments_rejected(self):
        result = self.validator.validate("Get-Process -Name python")
        self.assertFalse(result["valid"])

    def test_pipeline_rejected(self):
        result = self.validator.validate("Get-Process | Out-Host")
        self.assertFalse(result["valid"])

    def test_command_chaining_rejected(self):
        result = self.validator.validate("Get-Date; Get-Process")
        self.assertFalse(result["valid"])

    def test_variable_expansion_rejected(self):
        result = self.validator.validate("$env:PATH")
        self.assertFalse(result["valid"])

    def test_subexpression_rejected(self):
        result = self.validator.validate("$(Get-Date)")
        self.assertFalse(result["valid"])

    def test_empty_command_rejected(self):
        result = self.validator.validate("")
        self.assertFalse(result["valid"])

    def test_non_string_rejected(self):
        result = self.validator.validate(None)
        self.assertFalse(result["valid"])

    def test_whitespace_trimmed(self):
        result = self.validator.validate("  Get-Date  ")
        self.assertTrue(result["valid"])
        self.assertEqual(result["command"], "Get-Date")

    def test_version(self):
        self.assertEqual(self.validator.VERSION, "1.0")


if __name__ == "__main__":
    unittest.main()