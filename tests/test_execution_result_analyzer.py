import json
import unittest

from execution.execution_result_analyzer import (
    ExecutionResultAnalyzer,
)


class ExecutionResultAnalyzerTests(unittest.TestCase):

    def setUp(self):
        self.analyzer = ExecutionResultAnalyzer()

    def make_result(self, **overrides):
        result = {
            "engine_version": "1.1",
            "success": True,
            "status": "success",
            "command": "Get-Date",
            "output": "24 December 2026",
            "reason": "Command completed.",
            "duration_seconds": 0.3,
            "return_code": 0,
        }
        result.update(overrides)
        return result

    def test_success_result(self):
        report = self.analyzer.analyze(self.make_result())
        self.assertTrue(report["success"])
        self.assertEqual(report["execution_status"], "success")
        self.assertEqual(report["command"], "Get-Date")

    def test_timeout_result(self):
        report = self.analyzer.analyze(
            self.make_result(
                success=False,
                status="timeout",
                reason="Timed out",
            )
        )
        self.assertFalse(report["success"])
        self.assertIn("timed out", report["summary"].lower())

    def test_rejected_result(self):
        report = self.analyzer.analyze(
            self.make_result(
                success=False,
                status="rejected",
            )
        )
        self.assertFalse(report["success"])
        self.assertIn("validator", report["summary"])

    def test_approval_required_result(self):
        report = self.analyzer.analyze(
            self.make_result(
                success=False,
                status="approval_required",
            )
        )
        self.assertFalse(report["success"])
        self.assertIn("approval", report["summary"].lower())

    def test_nonzero_return_code(self):
        report = self.analyzer.analyze(
            self.make_result(return_code=5)
        )
        self.assertFalse(report["success"])
        self.assertIn("nonzero_return_code", report["findings"])

    def test_success_flag_mismatch(self):
        report = self.analyzer.analyze(
            self.make_result(success=False)
        )
        self.assertFalse(report["success"])
        self.assertIn("success_flag_mismatch", report["findings"])

    def test_empty_output(self):
        report = self.analyzer.analyze(
            self.make_result(output="")
        )
        self.assertTrue(report["success"])
        self.assertIn("empty_output", report["findings"])

    def test_output_preview_is_limited(self):
        report = self.analyzer.analyze(
            self.make_result(output="A" * 2000)
        )
        self.assertEqual(
            len(report["output_preview"]),
            ExecutionResultAnalyzer.MAX_PREVIEW_LENGTH,
        )
        self.assertTrue(report["output_truncated"])

    def test_invalid_result_type(self):
        with self.assertRaises(TypeError):
            self.analyzer.analyze("invalid")

    def test_invalid_status(self):
        with self.assertRaises(ValueError):
            self.analyzer.analyze(
                self.make_result(status="unknown")
            )

    def test_invalid_duration(self):
        with self.assertRaises(ValueError):
            self.analyzer.analyze(
                self.make_result(duration_seconds=-1)
            )

    def test_boolean_return_code_rejected(self):
        with self.assertRaises(TypeError):
            self.analyzer.analyze(
                self.make_result(return_code=True)
            )

    def test_json_serialization(self):
        report = self.analyzer.analyze(self.make_result())
        encoded = self.analyzer.to_json(report)
        decoded = json.loads(encoded)
        self.assertEqual(decoded["analyzer_version"], "1.0")

    def test_command_length_limit(self):
        with self.assertRaises(ValueError):
            self.analyzer.analyze(
                self.make_result(command="A" * 501)
            )


if __name__ == "__main__":
    unittest.main()