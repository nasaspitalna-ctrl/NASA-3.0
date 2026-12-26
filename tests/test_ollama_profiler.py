import json
import tempfile
import unittest
from pathlib import Path

from performance.ollama_profiler import OllamaProfiler


class FakeMonitor:
    def __init__(self):
        self.events = []

    def record(self, component, operation, elapsed_seconds, status="success"):
        self.events.append({
            "component": component,
            "operation": operation,
            "elapsed_seconds": elapsed_seconds,
            "status": status
        })


class FakeClient:
    model = "test-model"

    def __init__(self, result=None, error=None):
        self.result = result or {
            "success": True,
            "model": self.model,
            "response": "OK",
            "prompt_tokens": 10,
            "response_tokens": 5
        }
        self.error = error

    def chat(self, message, system=None, history=None):
        if self.error:
            raise self.error
        return self.result


class OllamaProfilerTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.log = Path(self.temp.name) / "ollama.jsonl"
        self.monitor = FakeMonitor()
        self.client = FakeClient()
        self.profiler = OllamaProfiler(
            self.client,
            monitor=self.monitor,
            log_path=self.log
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_successful_profile(self):
        result = self.profiler.profile_chat("test")
        self.assertTrue(result["success"])
        self.assertEqual(result["prompt_tokens"], 10)
        self.assertEqual(result["response_tokens"], 5)
        self.assertGreaterEqual(result["elapsed_seconds"], 0)

    def test_jsonl_record_created(self):
        self.profiler.profile_chat("test")
        records = [
            json.loads(line)
            for line in self.log.read_text(encoding="utf-8").splitlines()
        ]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["model"], "test-model")

    def test_monitor_receives_event(self):
        self.profiler.profile_chat("test")
        self.assertEqual(len(self.monitor.events), 1)
        self.assertEqual(self.monitor.events[0]["component"], "Ollama")

    def test_client_exception_is_recorded(self):
        profiler = OllamaProfiler(
            FakeClient(error=RuntimeError("test failure")),
            monitor=self.monitor,
            log_path=self.log
        )
        result = profiler.profile_chat("test")
        self.assertFalse(result["success"])
        self.assertIn("test failure", result["error"])

    def test_failed_api_result(self):
        client = FakeClient(result={
            "success": False,
            "model": "test-model",
            "error": "API unavailable",
            "elapsed_seconds": 0.1
        })
        profiler = OllamaProfiler(
            client, monitor=self.monitor, log_path=self.log
        )
        result = profiler.profile_chat("test")
        self.assertFalse(result["success"])
        self.assertEqual(result["error"], "API unavailable")

    def test_stats(self):
        self.profiler.profile_chat("first")
        self.profiler.profile_chat("second")
        stats = self.profiler.stats()
        self.assertEqual(stats["total_requests"], 2)
        self.assertEqual(stats["successful_requests"], 2)
        self.assertEqual(stats["failed_requests"], 0)

    def test_invalid_client_rejected(self):
        with self.assertRaises(ValueError):
            OllamaProfiler(None, log_path=self.log)


if __name__ == "__main__":
    unittest.main()