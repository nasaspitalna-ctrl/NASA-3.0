import json
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class PerformanceMonitor:
    """Thread-safe timing monitor with JSONL event logging."""

    VERSION = "1.0"

    def __init__(self, log_path=None, enabled=True):
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be a boolean.")

        root = Path(__file__).resolve().parents[1]

        self.log_path = Path(
            log_path or root / "logs" / "performance"
            / "component_timings.jsonl"
        )
        self.enabled = enabled
        self._lock = threading.Lock()

    def record(self, component, operation, elapsed_seconds, status="success"):
        if not self.enabled:
            return False

        if not isinstance(component, str) or not component.strip():
            raise ValueError("component must be a non-empty string.")

        if not isinstance(operation, str) or not operation.strip():
            raise ValueError("operation must be a non-empty string.")

        if (
            isinstance(elapsed_seconds, bool)
            or not isinstance(elapsed_seconds, (int, float))
            or elapsed_seconds < 0
        ):
            raise ValueError("elapsed_seconds must be a non-negative number.")

        if status not in ("success", "error"):
            raise ValueError("status must be success or error.")

        event = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "component": component,
            "operation": operation,
            "elapsed_seconds": round(float(elapsed_seconds), 6),
            "status": status,
        }

        line = json.dumps(event, ensure_ascii=False)

        with self._lock:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)

            with self.log_path.open("a", encoding="utf-8") as file:
                file.write(line + "\n")

        return True

    @contextmanager
    def measure(self, component, operation):
        if not self.enabled:
            yield
            return

        started = time.perf_counter()
        status = "success"

        try:
            yield
        except Exception:
            status = "error"
            raise
        finally:
            elapsed = time.perf_counter() - started
            self.record(
                component,
                operation,
                elapsed,
                status=status,
            )

    def get_events(self):
        if not self.log_path.is_file():
            return []

        events = []

        with self._lock:
            with self.log_path.open("r", encoding="utf-8") as file:
                for line in file:
                    if not line.strip():
                        continue

                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue

                    if isinstance(event, dict):
                        events.append(event)

        return events

    def stats(self):
        events = self.get_events()

        durations = [
            event["elapsed_seconds"]
            for event in events
            if isinstance(event.get("elapsed_seconds"), (int, float))
        ]

        return {
            "version": self.VERSION,
            "enabled": self.enabled,
            "total_events": len(events),
            "success_events": sum(
                1 for event in events
                if event.get("status") == "success"
            ),
            "error_events": sum(
                1 for event in events
                if event.get("status") == "error"
            ),
            "total_seconds": round(sum(durations), 6),
            "average_seconds": (
                round(sum(durations) / len(durations), 6)
                if durations else 0.0
            ),
        }