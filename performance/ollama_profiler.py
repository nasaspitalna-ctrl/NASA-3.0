import json
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .performance_monitor import PerformanceMonitor


class OllamaProfiler:
    """Collect timing and token metrics for OllamaClient calls."""

    VERSION = "1.0"

    def __init__(self, client, monitor=None, log_path=None):
        if client is None or not callable(getattr(client, "chat", None)):
            raise ValueError("client must provide a callable chat method.")

        self.client = client
        self.monitor = monitor if monitor is not None else PerformanceMonitor()

        root = Path(__file__).resolve().parents[1]
        self.log_path = Path(
            log_path or root / "logs" / "performance"
            / "ollama_profiles.jsonl"
        )
        self._lock = threading.Lock()

    @staticmethod
    def _valid_token_count(value):
        return (
            isinstance(value, int)
            and not isinstance(value, bool)
            and value >= 0
        )

    def profile_chat(self, message, system=None, history=None):
        started = time.perf_counter()
        status = "error"
        result = None
        call_error = None

        try:
            result = self.client.chat(
                message,
                system=system,
                history=history
            )

            if not isinstance(result, dict):
                raise TypeError("OllamaClient.chat must return a dictionary.")

            status = "success" if result.get("success") is True else "error"

        except Exception as exc:
            call_error = str(exc)

        elapsed = time.perf_counter() - started

        prompt_tokens = (
            result.get("prompt_tokens") if isinstance(result, dict) else None
        )
        response_tokens = (
            result.get("response_tokens") if isinstance(result, dict) else None
        )

        if not self._valid_token_count(prompt_tokens):
            prompt_tokens = None

        if not self._valid_token_count(response_tokens):
            response_tokens = None

        speed_estimate = None
        if response_tokens is not None and elapsed > 0:
            speed_estimate = round(response_tokens / elapsed, 3)

        metrics = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "profiler_version": self.VERSION,
            "model": (
                result.get("model", getattr(self.client, "model", "unknown"))
                if isinstance(result, dict) else
                getattr(self.client, "model", "unknown")
            ),
            "status": status,
            "elapsed_seconds": round(elapsed, 6),
            "prompt_tokens": prompt_tokens,
            "response_tokens": response_tokens,
            "response_tokens_per_total_second_estimate": speed_estimate,
            "error": (
                call_error or (
                    result.get("error")
                    if isinstance(result, dict) and status == "error"
                    else None
                )
            )
        }

        try:
            with self._lock:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
                with self.log_path.open("a", encoding="utf-8") as file:
                    file.write(
                        json.dumps(metrics, ensure_ascii=False) + "\n"
                    )
        except Exception as exc:
            metrics["telemetry_error"] = str(exc)

        try:
            self.monitor.record(
                "Ollama",
                "chat",
                elapsed,
                status=status
            )
        except Exception as exc:
            metrics["monitor_error"] = str(exc)

        metrics["success"] = status == "success"

        if isinstance(result, dict):
            metrics["response"] = result.get("response")

        return metrics

    def stats(self):
        if not self.log_path.is_file():
            records = []
        else:
            records = []
            with self._lock:
                with self.log_path.open("r", encoding="utf-8") as file:
                    for line in file:
                        try:
                            item = json.loads(line)
                        except json.JSONDecodeError:
                            continue

                        if isinstance(item, dict):
                            records.append(item)

        valid_times = [
            item["elapsed_seconds"]
            for item in records
            if isinstance(item.get("elapsed_seconds"), (int, float))
            and not isinstance(item.get("elapsed_seconds"), bool)
            and item["elapsed_seconds"] >= 0
        ]

        successful = [
            item for item in records
            if item.get("status") == "success"
        ]

        speeds = [
            item["response_tokens_per_total_second_estimate"]
            for item in successful
            if isinstance(
                item.get("response_tokens_per_total_second_estimate"),
                (int, float)
            )
        ]

        return {
            "version": self.VERSION,
            "total_requests": len(records),
            "successful_requests": len(successful),
            "failed_requests": sum(
                1 for item in records if item.get("status") == "error"
            ),
            "average_elapsed_seconds": (
                round(sum(valid_times) / len(valid_times), 6)
                if valid_times else 0.0
            ),
            "average_response_tokens_per_total_second_estimate": (
                round(sum(speeds) / len(speeds), 3)
                if speeds else None
            )
        }