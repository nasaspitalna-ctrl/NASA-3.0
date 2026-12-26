import json
import tempfile
import unittest
from pathlib import Path

from performance.performance_monitor import PerformanceMonitor


class PerformanceMonitorTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.log_path = Path(self.temp_dir.name) / "timings.jsonl"
        self.monitor = PerformanceMonitor(log_path=self.log_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_record_success(self):
        self.assertTrue(
            self.monitor.record("Analyzer", "analyze", 1.25)
        )

        events = self.monitor.get_events()

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["component"], "Analyzer")
        self.assertEqual(events[0]["status"], "success")
        self.assertEqual(events[0]["elapsed_seconds"], 1.25)

    def test_measure_records_success(self):
        with self.monitor.measure("Generator", "generate"):
            value = 10

        self.assertEqual(value, 10)
        self.assertEqual(len(self.monitor.get_events()), 1)
        self.assertEqual(
            self.monitor.get_events()[0]["status"],
            "success",
        )

    def test_measure_records_error_and_reraises(self):
        with self.assertRaises(RuntimeError):
            with self.monitor.measure("Pipeline", "run"):
                raise RuntimeError("expected test error")

        events = self.monitor.get_events()

        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["status"], "error")

    def test_disabled_monitor_does_not_write(self):
        monitor = PerformanceMonitor(
            log_path=self.log_path,
            enabled=False,
        )

        self.assertFalse(
            monitor.record("Analyzer", "analyze", 1.0)
        )

        with monitor.measure("Analyzer", "analyze"):
            pass

        self.assertFalse(self.log_path.exists())

    def test_invalid_component_rejected(self):
        with self.assertRaises(ValueError):
            self.monitor.record("", "run", 1.0)

    def test_invalid_duration_rejected(self):
        with self.assertRaises(ValueError):
            self.monitor.record("Core", "run", -1)

    def test_invalid_status_rejected(self):
        with self.assertRaises(ValueError):
            self.monitor.record("Core", "run", 1.0, "unknown")

    def test_stats(self):
        self.monitor.record("Core", "first", 1.0)
        self.monitor.record("Core", "second", 3.0, "error")

        result = self.monitor.stats()

        self.assertEqual(result["total_events"], 2)
        self.assertEqual(result["success_events"], 1)
        self.assertEqual(result["error_events"], 1)
        self.assertEqual(result["total_seconds"], 4.0)
        self.assertEqual(result["average_seconds"], 2.0)

    def test_jsonl_format(self):
        self.monitor.record("Core", "run", 0.5)

        lines = self.log_path.read_text(
            encoding="utf-8"
        ).splitlines()

        self.assertEqual(len(lines), 1)
        self.assertIsInstance(json.loads(lines[0]), dict)


if __name__ == "__main__":
    unittest.main()