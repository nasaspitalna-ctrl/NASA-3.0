import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from brain.ollama_client import OllamaClient


class OllamaClientConcurrencyTests(unittest.TestCase):

    def setUp(self):
        self.client = OllamaClient()

    def test_elapsed_time_is_isolated_between_requests(self):

        def fake_request(endpoint, payload):
            message = payload["messages"][-1]["content"]
            time.sleep(0.02 if message == "fast" else 0.12)

            return {
                "message": {"content": "response: " + message},
                "prompt_eval_count": 1,
                "eval_count": 1,
            }

        def run(message):
            result = self.client.chat(message)
            return result, self.client.last_elapsed, self.client.last_error

        with patch.object(self.client, "_request", side_effect=fake_request):
            with ThreadPoolExecutor(max_workers=2) as pool:
                fast_future = pool.submit(run, "fast")
                slow_future = pool.submit(run, "slow")

                fast = fast_future.result()
                slow = slow_future.result()

        self.assertTrue(fast[0]["success"])
        self.assertTrue(slow[0]["success"])

        self.assertLess(
            fast[0]["elapsed_seconds"],
            slow[0]["elapsed_seconds"]
        )

        self.assertEqual(fast[0]["elapsed_seconds"], fast[1])
        self.assertEqual(slow[0]["elapsed_seconds"], slow[1])

        self.assertIsNone(fast[2])
        self.assertIsNone(slow[2])

    def test_last_error_is_isolated_between_threads(self):

        barrier = threading.Barrier(2)

        def fake_request(endpoint, payload):
            message = payload["messages"][-1]["content"]
            barrier.wait(timeout=2)

            if message == "failure":
                raise RuntimeError("simulated failure")

            return {"message": {"content": "ok"}}

        def run(message):
            result = self.client.chat(message)
            return result, self.client.last_error

        with patch.object(self.client, "_request", side_effect=fake_request):
            with ThreadPoolExecutor(max_workers=2) as pool:
                failed_future = pool.submit(run, "failure")
                passed_future = pool.submit(run, "success")

                failed = failed_future.result()
                passed = passed_future.result()

        self.assertFalse(failed[0]["success"])
        self.assertEqual(failed[1], "simulated failure")

        self.assertTrue(passed[0]["success"])
        self.assertIsNone(passed[1])


if __name__ == "__main__":
    unittest.main()