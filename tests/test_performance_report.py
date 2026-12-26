import json
import tempfile
import unittest
from pathlib import Path

from performance.performance_report import PerformanceReport


class FakeMonitor:

    def stats(self):
        return {
            "total_events": 4,
            "success_events": 3,
            "error_events": 1,
            "total_seconds": 8.0,
            "average_seconds": 2.0,
        }


class FakeCache:

    def stats(self):
        return {
            "version": "1.1",
            "entries": 2,
            "hits": 3,
            "misses": 1,
            "stores": 2,
            "uncacheable": 0,
        }


class PerformanceReportTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_collect_monitor_statistics(self):
        report = PerformanceReport(
            monitor=FakeMonitor()
        ).collect()

        self.assertEqual(
            report["monitor"]["total_events"], 4
        )
        self.assertEqual(
            report["monitor"]["average_seconds"], 2.0
        )

    def test_collect_cache_statistics(self):
        report = PerformanceReport(
            validation_cache=FakeCache()
        ).collect()

        cache = report["validation_cache"]

        self.assertEqual(cache["hits"], 3)
        self.assertEqual(cache["misses"], 1)
        self.assertEqual(cache["hit_rate_percent"], 75.0)

    def test_missing_data_is_supported(self):
        report = PerformanceReport().collect()

        self.assertFalse(report["monitor"]["available"])
        self.assertEqual(report["ollama"]["total_requests"], 0)
        self.assertFalse(report["pipeline"]["available"])

    def test_ollama_jsonl_statistics(self):
        log = self.root / "ollama.jsonl"

        log.write_text(
            json.dumps({
                "success": True,
                "elapsed_seconds": 2.0,
                "response_tokens": 10,
            }) + "\n" +
            json.dumps({
                "success": False,
                "elapsed_seconds": 4.0,
                "response_tokens": 0,
            }) + "\n",
            encoding="utf-8"
        )

        report = PerformanceReport(
            ollama_log=log
        ).collect()

        ollama = report["ollama"]

        self.assertEqual(ollama["total_requests"], 2)
        self.assertEqual(ollama["successful_requests"], 1)
        self.assertEqual(ollama["failed_requests"], 1)
        self.assertEqual(ollama["average_elapsed_seconds"], 3.0)

    def test_invalid_jsonl_lines_are_ignored(self):
        log = self.root / "broken.jsonl"
        log.write_text(
            "not json\n" +
            json.dumps({
                "success": True,
                "elapsed_seconds": 1.0,
                "response_tokens": 5,
            }) + "\n",
            encoding="utf-8"
        )

        report = PerformanceReport(
            ollama_log=log
        ).collect()

        self.assertEqual(report["ollama"]["total_requests"], 1)

    def test_pipeline_stage_statistics(self):
        directory = self.root / "pipeline"
        directory.mkdir()

        data = {
            "performance": {
                "stages": {
                    "analysis": 2.0,
                    "generation": {
                        "elapsed_seconds": 4.0
                    }
                }
            }
        }

        (directory / "report.json").write_text(
            json.dumps(data),
            encoding="utf-8"
        )

        report = PerformanceReport(
            pipeline_report_dir=directory
        ).collect()

        self.assertTrue(report["pipeline"]["available"])
        self.assertEqual(
            report["pipeline"]["stages"]["analysis"]["average_seconds"],
            2.0
        )
        self.assertEqual(
            report["pipeline"]["stages"]["generation"]["average_seconds"],
            4.0
        )

    def test_json_export(self):
        reporter = PerformanceReport()
        output = self.root / "reports" / "report.json"

        reporter.export_json(output)

        self.assertTrue(output.is_file())

        with output.open("r", encoding="utf-8") as handle:
            data = json.load(handle)

        self.assertEqual(data["report_version"], "1.1")

    def test_text_export(self):
        reporter = PerformanceReport()
        output = self.root / "reports" / "report.txt"

        reporter.export_text(output)

        content = output.read_text(encoding="utf-8")

        self.assertIn("NASA 3.0 PERFORMANCE REPORT", content)
        self.assertIn("VALIDATION CACHE", content)

    def test_export_does_not_leave_temp_files(self):
        reporter = PerformanceReport()
        output = self.root / "report.json"

        reporter.export_json(output)

        self.assertFalse(
            (self.root / "report.json.tmp").exists()
        )

    def test_invalid_numeric_values_ignored(self):
        log = self.root / "numeric.jsonl"

        log.write_text(
            json.dumps({
                "success": True,
                "elapsed_seconds": -10,
                "response_tokens": True,
            }) + "\n",
            encoding="utf-8"
        )

        report = PerformanceReport(
            ollama_log=log
        ).collect()

        self.assertEqual(
            report["ollama"]["average_elapsed_seconds"], 0.0
        )
        self.assertEqual(
            report["ollama"]["total_response_tokens"], 0
        )


if __name__ == "__main__":
    unittest.main()