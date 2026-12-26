import json
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


VERSION = "1.0"


class SystemHealthDashboard:
    """Read-only diagnostic aggregator for NASA 3.0."""

    def __init__(
        self,
        root=None,
        core_url="http://127.0.0.1:8766",
        ollama_url="http://127.0.0.1:11434",
        model="nasa-qwen-core:1.0",
        timeout=3.0,
        resource_monitor=None,
        performance_monitor=None,
        validation_cache=None,
        http_get=None,
    ):
        self.root = Path(
            root or Path(__file__).resolve().parents[1]
        ).resolve()

        self.core_url = core_url.rstrip("/")
        self.ollama_url = ollama_url.rstrip("/")
        self.model = model
        self.timeout = timeout

        self.resource_monitor = resource_monitor
        self.performance_monitor = performance_monitor
        self.validation_cache = validation_cache
        self.http_get = http_get or self._http_get

        if timeout <= 0:
            raise ValueError("timeout must be positive")

    @staticmethod
    def _timestamp():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _http_get(url, timeout):
        request = urllib.request.Request(
            url,
            headers={"Accept": "application/json"},
            method="GET",
        )

        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({})
        )

        with opener.open(request, timeout=timeout) as response:
            if response.status != 200:
                raise RuntimeError(
                    "HTTP status {}".format(response.status)
                )

            return json.loads(
                response.read(2 * 1024 * 1024).decode("utf-8")
            )

    def _request(self, url):
        try:
            result = self.http_get(url, self.timeout)

            if not isinstance(result, dict):
                raise ValueError("Expected a JSON object")

            return {
                "available": True,
                "data": result,
                "error": None,
            }
        except Exception as exc:
            return {
                "available": False,
                "data": None,
                "error": "{}: {}".format(
                    type(exc).__name__, str(exc)[:300]
                ),
            }

    def _core_health(self):
        result = self._request(self.core_url + "/health")

        if not result["available"]:
            return {
                "available": False,
                "status": "OFFLINE",
                "error": result["error"],
            }

        data = result["data"]

        return {
            "available": True,
            "status": data.get("status", "UNKNOWN"),
            "name": data.get("name"),
            "version": data.get("version"),
            "mode": data.get("mode"),
            "ollama_online": data.get("ollama_online"),
            "model": data.get("model"),
            "model_available": data.get("model_available"),
            "memory_enabled": data.get("memory_enabled"),
            "application_execution": data.get(
                "application_execution"
            ),
            "external_access": data.get("external_access"),
            "error": None,
        }

    def _ollama_health(self):
        result = self._request(self.ollama_url + "/api/tags")

        if not result["available"]:
            return {
                "available": False,
                "status": "OFFLINE",
                "model": self.model,
                "model_available": False,
                "error": result["error"],
            }

        models = result["data"].get("models", [])

        if not isinstance(models, list):
            models = []

        names = [
            item.get("name")
            for item in models
            if isinstance(item, dict)
            and isinstance(item.get("name"), str)
        ]

        available = self.model in names or any(
            name.split(":")[0] == self.model.split(":")[0]
            for name in names
        )

        return {
            "available": True,
            "status": "ONLINE",
            "model": self.model,
            "model_available": available,
            "models_count": len(names),
            "error": None,
        }

    def _core_memory(self):
        result = self._request(
            self.core_url + "/memory/stats"
        )

        if not result["available"]:
            return {
                "available": False,
                "error": result["error"],
            }

        data = result["data"]

        return {
            "available": bool(data.get("success")),
            "statistics": data.get("memory"),
            "error": None if data.get("success") else (
                "Core memory endpoint reported failure"
            ),
        }

    def _resources(self):
        if self.resource_monitor is None:
            try:
                from performance.resource_monitor import ResourceMonitor
                monitor = ResourceMonitor()
            except Exception as exc:
                return {
                    "available": False,
                    "error": str(exc)[:300],
                }
        else:
            monitor = self.resource_monitor

        try:
            snapshot = monitor.quick_snapshot()

            if not isinstance(snapshot, dict):
                raise ValueError("Invalid resource snapshot")

            return {
                "available": True,
                "snapshot": snapshot,
                "error": None,
            }
        except Exception as exc:
            return {
                "available": False,
                "error": "{}: {}".format(
                    type(exc).__name__, str(exc)[:300]
                ),
            }

    def _performance(self):
        try:
            if self.performance_monitor is None:
                from performance.performance_monitor import PerformanceMonitor

                log_path = (
                    self.root / "logs" / "performance"
                    / "component_timings.jsonl"
                )

                monitor = PerformanceMonitor(log_path=log_path)
            else:
                monitor = self.performance_monitor

            stats = monitor.stats()

            if not isinstance(stats, dict):
                raise ValueError("Invalid performance statistics")

            return {
                "available": True,
                "statistics": stats,
                "error": None,
            }
        except Exception as exc:
            return {
                "available": False,
                "error": "{}: {}".format(
                    type(exc).__name__, str(exc)[:300]
                ),
            }

    def _cache(self):
        if self.validation_cache is None:
            return {
                "available": False,
                "reason": (
                    "Live ValidationCache instance was not supplied"
                ),
                "statistics": None,
            }

        try:
            stats = self.validation_cache.stats()

            if not isinstance(stats, dict):
                raise ValueError("Invalid cache statistics")

            return {
                "available": True,
                "statistics": stats,
                "reason": None,
            }
        except Exception as exc:
            return {
                "available": False,
                "statistics": None,
                "reason": "{}: {}".format(
                    type(exc).__name__, str(exc)[:300]
                ),
            }

    def _pipeline(self):
        directory = self.root / "logs" / "integration_reports"

        if not directory.is_dir():
            return {
                "available": False,
                "report": None,
                "error": "Pipeline report directory not found",
            }

        files = sorted(
            directory.glob("*.json"),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )

        for path in files:
            try:
                with path.open("r", encoding="utf-8-sig") as handle:
                    data = json.load(handle)

                if not isinstance(data, dict):
                    continue

                return {
                    "available": True,
                    "report_file": str(path),
                    "status": data.get("status", "UNKNOWN"),
                    "stage": data.get("stage"),
                    "project_name": data.get("project_name"),
                    "published": data.get("published"),
                    "finished_at": data.get("finished_at"),
                    "error": None,
                }
            except (OSError, ValueError, json.JSONDecodeError):
                continue

        return {
            "available": False,
            "report": None,
            "error": "No readable pipeline report found",
        }

    def _errors(self):
        paths = [
            self.root / "logs" / "core_error.log",
        ]

        result = {
            "available": True,
            "files_checked": 0,
            "matching_lines": 0,
            "files": [],
        }

        for path in paths:
            if not path.is_file():
                continue

            result["files_checked"] += 1
            matches = 0

            try:
                with path.open(
                    "r", encoding="utf-8", errors="replace"
                ) as handle:
                    for line in handle:
                        upper = line.upper()
                        if "ERROR" in upper or "TRACEBACK" in upper:
                            matches += 1

                result["matching_lines"] += matches
                result["files"].append({
                    "name": path.name,
                    "matching_lines": matches,
                })
            except OSError:
                result["available"] = False

        return result

    def collect(self):
        components = {
            "core": self._core_health(),
            "ollama": self._ollama_health(),
            "memory": self._core_memory(),
            "resources": self._resources(),
            "performance": self._performance(),
            "validation_cache": self._cache(),
            "pipeline": self._pipeline(),
            "errors": self._errors(),
        }

        core_ok = (
            components["core"].get("available")
            and components["core"].get("status") == "ONLINE"
        )

        ollama_ok = (
            components["ollama"].get("available")
            and components["ollama"].get("model_available")
        )

        if not core_ok or not ollama_ok:
            overall = "DEGRADED"
        elif not components["resources"].get("available"):
            overall = "DEGRADED"
        else:
            overall = "HEALTHY"

        return {
            "dashboard_version": VERSION,
            "generated_at": self._timestamp(),
            "overall_status": overall,
            "components": components,
        }

    def export_json(self, path):
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)

        report = self.collect()
        temporary = target.with_name(target.name + ".tmp")

        try:
            with temporary.open("w", encoding="utf-8") as handle:
                json.dump(
                    report,
                    handle,
                    ensure_ascii=False,
                    indent=2,
                )
                handle.write("\n")

            temporary.replace(target)
        finally:
            if temporary.exists():
                temporary.unlink()

        return report


if __name__ == "__main__":
    dashboard = SystemHealthDashboard()
    report = dashboard.collect()

    print(json.dumps(
        report,
        indent=2,
        ensure_ascii=False,
    ))