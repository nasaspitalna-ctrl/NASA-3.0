import json
import threading
from datetime import datetime, timezone
from pathlib import Path


class ExecutionLogger:
    """Thread-safe JSONL audit log for PowerShell execution attempts."""

    VERSION = "1.0"
    MAX_TEXT_LENGTH = 1000

    def __init__(self, log_path=None):
        root = Path(__file__).resolve().parents[1]

        self.log_path = Path(
            log_path or root / "logs" / "execution"
            / "powershell_execution.jsonl"
        )
        self._lock = threading.Lock()

    @staticmethod
    def _timestamp():
        return datetime.now(timezone.utc).isoformat()

    @classmethod
    def _safe_text(cls, value):
        if value is None:
            return None

        return str(value)[:cls.MAX_TEXT_LENGTH]

    def record(
        self,
        command,
        status,
        duration_seconds=0.0,
        reason=None,
        return_code=None,
        output=None,
    ):
        if status not in (
            "success",
            "rejected",
            "approval_required",
            "error",
            "timeout",
        ):
            raise ValueError("Invalid execution status.")

        if (
            isinstance(duration_seconds, bool)
            or not isinstance(duration_seconds, (int, float))
            or duration_seconds < 0
        ):
            raise ValueError("Invalid duration.")

        if return_code is not None and (
            isinstance(return_code, bool)
            or not isinstance(return_code, int)
        ):
            raise ValueError("Invalid return code.")

        event = {
            "timestamp": self._timestamp(),
            "logger_version": self.VERSION,
            "command": self._safe_text(command),
            "status": status,
            "duration_seconds": round(float(duration_seconds), 6),
            "reason": self._safe_text(reason),
            "return_code": return_code,
            "output": self._safe_text(output),
        }

        line = json.dumps(event, ensure_ascii=False)

        with self._lock:
            self.log_path.parent.mkdir(
                parents=True,
                exist_ok=True,
            )

            with self.log_path.open(
                "a",
                encoding="utf-8",
            ) as handle:
                handle.write(line + "\n")

        return event

    def get_events(self):
        if not self.log_path.is_file():
            return []

        events = []

        with self._lock:
            with self.log_path.open(
                "r",
                encoding="utf-8",
            ) as handle:
                for line in handle:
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

        counts = {
            "success": 0,
            "rejected": 0,
            "approval_required": 0,
            "error": 0,
            "timeout": 0,
        }

        for event in events:
            status = event.get("status")
            if status in counts:
                counts[status] += 1

        return {
            "version": self.VERSION,
            "total_events": len(events),
            "status_counts": counts,
        }