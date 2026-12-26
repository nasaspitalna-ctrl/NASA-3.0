import json
import tempfile
import threading
import time
import unittest

from pathlib import Path
from unittest.mock import patch

from performance.resource_monitor import ResourceMonitor, VERSION


class TestResourceMonitorV11(unittest.TestCase):

    def setUp(self):
        self.monitor = ResourceMonitor()

    @staticmethod
    def fake_snapshot(interval):
        time.sleep(interval)
        return {
            "monitor_version": VERSION,
            "timestamp": "2026-12-24T19:00:00+00:00",
            "platform": "Windows",
            "cpu": {
                "usage_percent": 95.0,
                "logical_processors": 6,
            },
            "memory": {
                "total_bytes": 1000,
                "available_bytes": 100,
                "used_bytes": 900,
                "usage_percent": 90.0,
            },
            "process": {
                "pid": 1234,
                "memory": {
                    "working_set_bytes": 500,
                    "peak_working_set_bytes": 600,
                    "pagefile_bytes": 300,
                },
            },
        }

    def test_version_updated(self):
        self.assertEqual(VERSION, "1.1")

    def test_monitor_collects_samples(self):
        with patch.object(
            self.monitor,
            "snapshot",
            side_effect=self.fake_snapshot,
        ):
            result = self.monitor.monitor(
                duration_seconds=0.25,
                interval=0.1,
            )

        self.assertEqual(result["status"], "completed")
        self.assertGreaterEqual(result["samples_count"], 2)

    def test_peak_and_average_statistics(self):
        values = [20.0, 40.0, 60.0]
        observed = []

        def fake(interval):
            value = values[len(observed) % len(values)]
            observed.append(value)

            sample = TestResourceMonitorV11.fake_snapshot(interval)
            sample["cpu"]["usage_percent"] = value
            sample["memory"]["usage_percent"] = value
            return sample

        with patch.object(
            self.monitor,
            "snapshot",
            side_effect=fake,
        ):
            result = self.monitor.monitor(
                duration_seconds=0.8,
                interval=0.1,
            )

        self.assertGreaterEqual(len(observed), 3)
        self.assertEqual(result["samples_count"], len(observed))

        expected_average = sum(observed) / len(observed)
        expected_peak = max(observed)

        self.assertAlmostEqual(
            result["statistics"]["cpu"]["average_percent"],
            expected_average,
            places=2,
        )
        self.assertEqual(
            result["statistics"]["cpu"]["peak_percent"],
            expected_peak,
        )
    def test_high_resource_alerts(self):
        with patch.object(
            self.monitor,
            "snapshot",
            side_effect=self.fake_snapshot,
        ):
            result = self.monitor.monitor(
                duration_seconds=0.15,
                interval=0.1,
                cpu_threshold=80,
                memory_threshold=80,
            )

        self.assertGreater(result["alerts_count"], 0)
        self.assertTrue(
            any(a["type"] == "high_cpu" for a in result["alerts"])
        )
        self.assertTrue(
            any(a["type"] == "high_memory" for a in result["alerts"])
        )

    def test_jsonl_history(self):
        with tempfile.TemporaryDirectory() as directory:
            history = Path(directory) / "history.jsonl"

            with patch.object(
                self.monitor,
                "snapshot",
                side_effect=self.fake_snapshot,
            ):
                result = self.monitor.monitor(
                    duration_seconds=0.15,
                    interval=0.1,
                    history_path=history,
                )

            self.assertTrue(history.is_file())

            lines = history.read_text(
                encoding="utf-8"
            ).splitlines()

            self.assertEqual(len(lines), result["samples_count"])

            for line in lines:
                record = json.loads(line)
                self.assertIn("cpu", record)
                self.assertIn("alerts", record)

    def test_stop_event(self):
        stop_event = threading.Event()

        def fake(interval):
            sample = self.fake_snapshot(interval)
            stop_event.set()
            return sample

        with patch.object(
            self.monitor,
            "snapshot",
            side_effect=fake,
        ):
            result = self.monitor.monitor(
                duration_seconds=10,
                interval=0.1,
                stop_event=stop_event,
            )

        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["samples_count"], 1)

    def test_invalid_duration(self):
        for value in (0, -1, 3601, True, "10", float("nan")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.monitor.monitor(
                        duration_seconds=value
                    )

    def test_invalid_threshold(self):
        for value in (-1, 101, True, float("inf")):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    self.monitor.monitor(
                        duration_seconds=1,
                        cpu_threshold=value,
                    )

    def test_invalid_stop_event(self):
        with self.assertRaises(ValueError):
            self.monitor.monitor(
                duration_seconds=1,
                stop_event=object(),
            )


if __name__ == "__main__":
    unittest.main()