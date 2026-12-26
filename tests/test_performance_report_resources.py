import json
import tempfile
import unittest

from pathlib import Path

from performance.performance_report import PerformanceReport


class ResourceReportTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def write_history(self, records):
        path = self.root / "resources.jsonl"
        with path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record) + "\n")
        return path

    @staticmethod
    def sample(cpu, ram, working_set, alerts=None):
        return {
            "monitor_version": "1.1",
            "cpu": {"usage_percent": cpu},
            "memory": {"usage_percent": ram},
            "process": {
                "memory": {
                    "working_set_bytes": working_set
                }
            },
            "alerts": alerts or [],
        }

    def test_report_version_updated(self):
        self.assertEqual(PerformanceReport.VERSION, "1.1")

    def test_resource_statistics(self):
        history = self.write_history([
            self.sample(20, 40, 1000),
            self.sample(60, 80, 3000),
        ])

        result = PerformanceReport(
            resource_history=history
        ).collect()["resources"]

        self.assertTrue(result["available"])
        self.assertEqual(result["samples_count"], 2)
        self.assertEqual(result["cpu"]["average_percent"], 40.0)
        self.assertEqual(result["cpu"]["peak_percent"], 60)
        self.assertEqual(result["memory"]["average_percent"], 60.0)
        self.assertEqual(result["memory"]["peak_percent"], 80)
        self.assertEqual(
            result["process"]["average_working_set_bytes"], 2000.0
        )
        self.assertEqual(
            result["process"]["peak_working_set_bytes"], 3000
        )

    def test_alert_statistics(self):
        history = self.write_history([
            self.sample(95, 92, 1000, [
                {"type": "high_cpu"},
                {"type": "high_memory"},
            ]),
            self.sample(91, 50, 2000, [
                {"type": "high_cpu"},
            ]),
        ])

        result = PerformanceReport(
            resource_history=history
        ).collect()["resources"]

        self.assertEqual(result["alerts_count"], 3)
        self.assertEqual(result["alerts"]["high_cpu"], 2)
        self.assertEqual(result["alerts"]["high_memory"], 1)

    def test_missing_history_supported(self):
        result = PerformanceReport(
            resource_history=self.root / "missing.jsonl"
        ).collect()["resources"]

        self.assertFalse(result["available"])
        self.assertEqual(result["samples_count"], 0)

    def test_invalid_history_lines_ignored(self):
        history = self.root / "broken.jsonl"
        history.write_text(
            "invalid json\n" +
            json.dumps(self.sample(50, 60, 1500)) + "\n",
            encoding="utf-8",
        )

        result = PerformanceReport(
            resource_history=history
        ).collect()["resources"]

        self.assertTrue(result["available"])
        self.assertEqual(result["samples_count"], 1)
        self.assertEqual(result["cpu"]["peak_percent"], 50)

    def test_invalid_numeric_values_ignored(self):
        history = self.write_history([
            self.sample(True, -5, True),
            self.sample(120, 101, -1),
        ])

        result = PerformanceReport(
            resource_history=history
        ).collect()["resources"]

        self.assertIsNone(result["cpu"]["average_percent"])
        self.assertIsNone(result["memory"]["average_percent"])
        self.assertIsNone(
            result["process"]["average_working_set_bytes"]
        )

    def test_text_export_contains_resources(self):
        history = self.write_history([
            self.sample(25, 45, 2048)
        ])

        reporter = PerformanceReport(resource_history=history)
        output = self.root / "report.txt"
        reporter.export_text(output)

        content = output.read_text(encoding="utf-8")
        self.assertIn("SYSTEM RESOURCES", content)
        self.assertIn("CPU average:", content)
        self.assertIn("RAM peak:", content)

    def test_json_export_contains_resources(self):
        history = self.write_history([
            self.sample(25, 45, 2048)
        ])

        reporter = PerformanceReport(resource_history=history)
        output = self.root / "report.json"
        reporter.export_json(output)

        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertIn("resources", data)
        self.assertEqual(data["resources"]["samples_count"], 1)

    def test_old_constructor_arguments_remain_compatible(self):
        reporter = PerformanceReport(
            None, None, None, None
        )
        result = reporter.collect()

        self.assertIn("monitor", result)
        self.assertIn("ollama", result)
        self.assertIn("pipeline", result)
        self.assertIn("validation_cache", result)
        self.assertIn("resources", result)

    def test_no_resource_history_is_supported(self):
        result = PerformanceReport().collect()
        self.assertFalse(result["resources"]["available"])


if __name__ == "__main__":
    unittest.main()