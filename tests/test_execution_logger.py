import json
import tempfile
import unittest

from pathlib import Path

from execution.execution_logger import ExecutionLogger


class ExecutionLoggerTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "execution.jsonl"
        self.logger = ExecutionLogger(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_record_event(self):
        event = self.logger.record(
            "Get-Date",
            "success",
            duration_seconds=0.1,
        )
        self.assertEqual(event["status"], "success")

    def test_event_persisted(self):
        self.logger.record("Get-Date", "success")
        events = self.logger.get_events()
        self.assertEqual(len(events), 1)

    def test_invalid_status(self):
        with self.assertRaises(ValueError):
            self.logger.record("Get-Date", "unknown")

    def test_invalid_duration(self):
        with self.assertRaises(ValueError):
            self.logger.record("Get-Date", "success", -1)

    def test_invalid_return_code(self):
        with self.assertRaises(ValueError):
            self.logger.record(
                "Get-Date",
                "success",
                return_code=True,
            )

    def test_statistics(self):
        self.logger.record("Get-Date", "success")
        self.logger.record("Remove-Item", "rejected")
        stats = self.logger.stats()

        self.assertEqual(stats["total_events"], 2)
        self.assertEqual(stats["status_counts"]["success"], 1)
        self.assertEqual(stats["status_counts"]["rejected"], 1)

    def test_corrupt_line_skipped(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            "invalid json\n",
            encoding="utf-8",
        )
        self.logger.record("Get-Date", "success")

        self.assertEqual(len(self.logger.get_events()), 1)

    def test_long_output_truncated(self):
        event = self.logger.record(
            "Get-Date",
            "success",
            output="X" * 2000,
        )
        self.assertEqual(
            len(event["output"]),
            ExecutionLogger.MAX_TEXT_LENGTH,
        )

    def test_missing_log(self):
        self.assertEqual(self.logger.get_events(), [])

    def test_all_statuses(self):
        statuses = [
            "success",
            "rejected",
            "approval_required",
            "error",
            "timeout",
        ]

        for status in statuses:
            self.logger.record("Get-Date", status)

        self.assertEqual(self.logger.stats()["total_events"], 5)


if __name__ == "__main__":
    unittest.main()