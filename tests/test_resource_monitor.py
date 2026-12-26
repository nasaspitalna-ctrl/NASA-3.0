import unittest
from unittest.mock import patch

from performance.resource_monitor import ResourceMonitor


class TestResourceMonitor(unittest.TestCase):

    def setUp(self):
        self.monitor = ResourceMonitor()

    def test_quick_snapshot_structure(self):
        result = self.monitor.quick_snapshot()

        self.assertIn("cpu", result)
        self.assertIn("memory", result)
        self.assertIn("process", result)
        self.assertIsNone(result["cpu"]["usage_percent"])

    def test_snapshot_structure(self):
        with patch.object(self.monitor, "_cpu_percent", return_value=25.5):
            with patch.object(self.monitor, "_memory", return_value={
                "total_bytes": 1000,
                "available_bytes": 400,
                "used_bytes": 600,
                "usage_percent": 60.0,
            }):
                with patch.object(self.monitor, "_process_memory", return_value={
                    "working_set_bytes": 100,
                    "peak_working_set_bytes": 150,
                    "pagefile_bytes": 50,
                }):
                    result = self.monitor.snapshot(interval=0.1)

        self.assertEqual(result["cpu"]["usage_percent"], 25.5)
        self.assertEqual(result["memory"]["usage_percent"], 60.0)
        self.assertEqual(
            result["process"]["memory"]["working_set_bytes"], 100
        )

    def test_invalid_interval_too_small(self):
        with self.assertRaises(ValueError):
            self.monitor.snapshot(interval=0.01)

    def test_invalid_interval_too_large(self):
        with self.assertRaises(ValueError):
            self.monitor.snapshot(interval=11)

    def test_invalid_interval_type(self):
        with self.assertRaises(ValueError):
            self.monitor.snapshot(interval="one")

    def test_boolean_interval_rejected(self):
        with self.assertRaises(ValueError):
            self.monitor.snapshot(interval=True)

    def test_cpu_percentage_is_bounded(self):
        self.monitor._windows = True
        with patch.object(
            self.monitor,
            "_windows_cpu_times",
            side_effect=[(0, 100, 100), (0, 200, 200)]
        ):
            result = self.monitor._cpu_percent(0)

        self.assertGreaterEqual(result, 0)
        self.assertLessEqual(result, 100)

    def test_timestamp_is_present(self):
        result = self.monitor.quick_snapshot()
        self.assertTrue(result["timestamp"])
        self.assertTrue(result["platform"])

    def test_process_pid_is_present(self):
        result = self.monitor.quick_snapshot()
        self.assertGreater(result["process"]["pid"], 0)


if __name__ == "__main__":
    unittest.main()