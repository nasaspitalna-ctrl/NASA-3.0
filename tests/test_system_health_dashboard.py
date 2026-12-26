import json
import tempfile
import unittest

from pathlib import Path

from quality.system_health_dashboard import SystemHealthDashboard


class FakeResourceMonitor:
    def quick_snapshot(self):
        return {
            "cpu": {"usage_percent": None},
            "memory": {"usage_percent": 30.0},
            "process": {"memory": {"working_set_bytes": 1000}},
        }


class FakePerformanceMonitor:
    def stats(self):
        return {
            "total_events": 5,
            "success_events": 4,
            "error_events": 1,
        }


class FakeCache:
    def stats(self):
        return {
            "entries": 3,
            "hits": 4,
            "misses": 1,
        }


class SystemHealthDashboardTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        self.responses = {
            "http://core/health": {
                "name": "NASA Core",
                "status": "ONLINE",
                "version": "3.0.0-dev",
                "mode": "LOCAL_AI",
                "ollama_online": True,
                "model": "nasa-qwen-core:1.0",
                "model_available": True,
                "memory_enabled": True,
                "application_execution": False,
                "external_access": False,
            },
            "http://core/memory/stats": {
                "success": True,
                "memory": {
                    "sessions": 4,
                    "messages": 8,
                },
            },
            "http://ollama/api/tags": {
                "models": [
                    {"name": "nasa-qwen-core:1.0"}
                ]
            },
        }

        def fake_get(url, timeout):
            if url not in self.responses:
                raise OSError("Unavailable")
            return self.responses[url]

        self.dashboard = SystemHealthDashboard(
            root=self.root,
            core_url="http://core",
            ollama_url="http://ollama",
            resource_monitor=FakeResourceMonitor(),
            performance_monitor=FakePerformanceMonitor(),
            validation_cache=FakeCache(),
            http_get=fake_get,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_dashboard_version(self):
        self.assertEqual(
            self.dashboard.collect()["dashboard_version"],
            "1.0",
        )

    def test_core_health(self):
        result = self.dashboard.collect()
        self.assertTrue(result["components"]["core"]["available"])
        self.assertEqual(
            result["components"]["core"]["status"],
            "ONLINE",
        )

    def test_ollama_model_available(self):
        result = self.dashboard.collect()
        self.assertTrue(
            result["components"]["ollama"]["model_available"]
        )

    def test_memory_statistics(self):
        result = self.dashboard.collect()
        memory = result["components"]["memory"]
        self.assertTrue(memory["available"])
        self.assertEqual(memory["statistics"]["messages"], 8)

    def test_resource_snapshot(self):
        result = self.dashboard.collect()
        self.assertTrue(result["components"]["resources"]["available"])

    def test_performance_statistics(self):
        result = self.dashboard.collect()
        self.assertEqual(
            result["components"]["performance"]["statistics"]["total_events"],
            5,
        )

    def test_cache_statistics(self):
        result = self.dashboard.collect()
        self.assertEqual(
            result["components"]["validation_cache"]["statistics"]["hits"],
            4,
        )

    def test_pipeline_latest_report(self):
        directory = self.root / "logs" / "integration_reports"
        directory.mkdir(parents=True)

        (directory / "pipeline.json").write_text(
            json.dumps({
                "status": "success",
                "stage": "completed",
                "project_name": "TestProject",
                "published": True,
            }),
            encoding="utf-8",
        )

        result = self.dashboard.collect()
        pipeline = result["components"]["pipeline"]

        self.assertTrue(pipeline["available"])
        self.assertEqual(pipeline["project_name"], "TestProject")

    def test_component_failure_does_not_stop_collection(self):
        self.responses.pop("http://core/health")

        result = self.dashboard.collect()

        self.assertFalse(result["components"]["core"]["available"])
        self.assertTrue(result["components"]["resources"]["available"])
        self.assertIn("overall_status", result)

    def test_missing_cache_is_reported_honestly(self):
        dashboard = SystemHealthDashboard(
            root=self.root,
            http_get=lambda url, timeout: self.responses[url],
            resource_monitor=FakeResourceMonitor(),
            performance_monitor=FakePerformanceMonitor(),
        )

        result = dashboard.collect()

        self.assertFalse(
            result["components"]["validation_cache"]["available"]
        )

    def test_json_export(self):
        output = self.root / "reports" / "health.json"

        self.dashboard.export_json(output)

        self.assertTrue(output.is_file())

        data = json.loads(output.read_text(encoding="utf-8"))

        self.assertEqual(data["dashboard_version"], "1.0")
        self.assertIn("components", data)

    def test_timeout_validation(self):
        with self.assertRaises(ValueError):
            SystemHealthDashboard(timeout=0)

    def test_ollama_unavailable_is_reported(self):
        self.responses.pop("http://ollama/api/tags")

        result = self.dashboard.collect()

        self.assertFalse(result["components"]["ollama"]["available"])
        self.assertEqual(result["overall_status"], "DEGRADED")


if __name__ == "__main__":
    unittest.main()