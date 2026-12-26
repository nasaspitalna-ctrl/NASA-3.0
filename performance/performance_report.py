import json
import statistics
from datetime import datetime, timezone
from pathlib import Path


class PerformanceReport:
    """Collect and export NASA performance metrics."""

    VERSION = "1.1"

    def __init__(
        self,
        monitor=None,
        ollama_log=None,
        pipeline_report_dir=None,
        validation_cache=None,
        resource_history=None,
    ):
        self.monitor = monitor
        self.ollama_log = (
            Path(ollama_log) if ollama_log is not None else None
        )
        self.pipeline_report_dir = (
            Path(pipeline_report_dir)
            if pipeline_report_dir is not None else None
        )
        self.validation_cache = validation_cache
        self.resource_history = (
            Path(resource_history)
            if resource_history is not None else None
        )

    @staticmethod
    def _safe_number(value):
        if isinstance(value, bool):
            return None

        if isinstance(value, (int, float)):
            if value >= 0:
                return float(value)

        return None

    @staticmethod
    def _read_jsonl(path):
        records = []

        if path is None or not path.is_file():
            return records

        try:
            with path.open("r", encoding="utf-8") as handle:
                for line in handle:
                    try:
                        item = json.loads(line)

                        if isinstance(item, dict):
                            records.append(item)

                    except (ValueError, TypeError):
                        continue

        except OSError:
            return []

        return records

    def _monitor_stats(self):
        if self.monitor is None:
            return {
                "available": False,
                "total_events": 0,
                "success_events": 0,
                "error_events": 0,
                "total_seconds": 0.0,
                "average_seconds": 0.0,
            }

        try:
            result = self.monitor.stats()

            if not isinstance(result, dict):
                raise ValueError("Invalid monitor statistics")

            return {
                "available": True,
                "total_events": result.get("total_events", 0),
                "success_events": result.get("success_events", 0),
                "error_events": result.get("error_events", 0),
                "total_seconds": result.get("total_seconds", 0.0),
                "average_seconds": result.get("average_seconds", 0.0),
            }

        except Exception as exc:
            return {
                "available": False,
                "error": str(exc),
            }

    def _ollama_stats(self):
        records = self._read_jsonl(self.ollama_log)

        elapsed = []
        response_tokens = []
        successful = 0
        failed = 0

        for record in records:
            status = record.get("status")

            if status == "success" or record.get("success") is True:
                successful += 1
            elif status == "error" or record.get("success") is False:
                failed += 1

            duration = self._safe_number(
                record.get("elapsed_seconds")
            )

            if duration is not None:
                elapsed.append(duration)

            tokens = self._safe_number(
                record.get("response_tokens")
            )

            if tokens is not None:
                response_tokens.append(tokens)

        return {
            "available": self.ollama_log is not None,
            "total_requests": len(records),
            "successful_requests": successful,
            "failed_requests": failed,
            "average_elapsed_seconds": (
                statistics.mean(elapsed) if elapsed else 0.0
            ),
            "max_elapsed_seconds": max(elapsed) if elapsed else 0.0,
            "total_response_tokens": sum(response_tokens),
        }

    def _pipeline_stats(self):
        result = {
            "available": False,
            "reports_found": 0,
            "stages": {},
        }

        directory = self.pipeline_report_dir

        if directory is None or not directory.is_dir():
            return result

        totals = {}
        counts = {}

        for path in directory.glob("*.json"):
            try:
                with path.open("r", encoding="utf-8-sig") as handle:
                    report = json.load(handle)

                if not isinstance(report, dict):
                    continue

                performance = report.get("performance", {})
                stages = performance.get("stages", {})

                if not isinstance(stages, dict):
                    continue

                result["reports_found"] += 1

                for name, value in stages.items():
                    if not isinstance(name, str):
                        continue

                    duration = self._safe_number(value)

                    if duration is None and isinstance(value, dict):
                        duration = self._safe_number(
                            value.get("elapsed_seconds")
                        )

                    if duration is None:
                        continue

                    totals[name] = totals.get(name, 0.0) + duration
                    counts[name] = counts.get(name, 0) + 1

            except (OSError, ValueError, TypeError):
                continue

        result["available"] = result["reports_found"] > 0

        result["stages"] = {
            name: {
                "runs": counts[name],
                "total_seconds": round(totals[name], 6),
                "average_seconds": round(
                    totals[name] / counts[name], 6
                ),
            }
            for name in sorted(totals)
        }

        return result

    def _cache_stats(self):
        if self.validation_cache is None:
            return {
                "available": False,
                "hits": 0,
                "misses": 0,
                "hit_rate_percent": 0.0,
            }

        try:
            stats = self.validation_cache.stats()

            hits = int(stats.get("hits", 0))
            misses = int(stats.get("misses", 0))
            total = hits + misses

            return {
                "available": True,
                "version": stats.get("version"),
                "entries": stats.get("entries", 0),
                "hits": hits,
                "misses": misses,
                "stores": stats.get("stores", 0),
                "uncacheable": stats.get("uncacheable", 0),
                "hit_rate_percent": (
                    round(hits / total * 100, 2)
                    if total else 0.0
                ),
            }

        except Exception as exc:
            return {
                "available": False,
                "error": str(exc),
            }

    def _resource_stats(self):
        path = self.resource_history

        empty = {
            "available": False,
            "monitor_version": None,
            "samples_count": 0,
            "cpu": {
                "average_percent": None,
                "peak_percent": None,
            },
            "memory": {
                "average_percent": None,
                "peak_percent": None,
            },
            "process": {
                "average_working_set_bytes": None,
                "peak_working_set_bytes": None,
            },
            "alerts_count": 0,
            "alerts": {},
        }

        if path is None or not path.is_file():
            return empty

        records = self._read_jsonl(path)

        cpu_values = []
        memory_values = []
        process_values = []
        alert_counts = {}
        versions = set()

        for record in records:
            version = record.get("monitor_version")
            if isinstance(version, str):
                versions.add(version)

            cpu = record.get("cpu")
            if isinstance(cpu, dict):
                value = self._safe_number(
                    cpu.get("usage_percent")
                )
                if value is not None and value <= 100:
                    cpu_values.append(value)

            memory = record.get("memory")
            if isinstance(memory, dict):
                value = self._safe_number(
                    memory.get("usage_percent")
                )
                if value is not None and value <= 100:
                    memory_values.append(value)

            process = record.get("process")
            if isinstance(process, dict):
                process_memory = process.get("memory")
                if isinstance(process_memory, dict):
                    value = self._safe_number(
                        process_memory.get("working_set_bytes")
                    )
                    if value is not None:
                        process_values.append(value)

            alerts = record.get("alerts")
            if isinstance(alerts, list):
                for alert in alerts:
                    if not isinstance(alert, dict):
                        continue

                    alert_type = alert.get("type")
                    if (
                        isinstance(alert_type, str)
                        and alert_type
                    ):
                        alert_counts[alert_type] = (
                            alert_counts.get(alert_type, 0) + 1
                        )

        def average(values):
            return round(sum(values) / len(values), 2) if values else None

        def peak(values):
            return max(values) if values else None

        return {
            "available": True,
            "monitor_version": (
                sorted(versions)[-1] if versions else None
            ),
            "samples_count": len(records),
            "cpu": {
                "average_percent": average(cpu_values),
                "peak_percent": peak(cpu_values),
            },
            "memory": {
                "average_percent": average(memory_values),
                "peak_percent": peak(memory_values),
            },
            "process": {
                "average_working_set_bytes": average(process_values),
                "peak_working_set_bytes": peak(process_values),
            },
            "alerts_count": sum(alert_counts.values()),
            "alerts": dict(sorted(alert_counts.items())),
        }

    def collect(self):
        return {
            "report_version": self.VERSION,
            "generated_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "monitor": self._monitor_stats(),
            "ollama": self._ollama_stats(),
            "pipeline": self._pipeline_stats(),
            "validation_cache": self._cache_stats(),
            "resources": self._resource_stats(),
        }

    def export_json(self, output_path, data=None):
        report = data if data is not None else self.collect()

        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        temporary = path.with_name(path.name + ".tmp")

        try:
            with temporary.open("w", encoding="utf-8") as handle:
                json.dump(
                    report,
                    handle,
                    ensure_ascii=False,
                    indent=2,
                )
                handle.write("\n")
                handle.flush()

            temporary.replace(path)

        finally:
            if temporary.exists():
                temporary.unlink()

        return path

    def export_text(self, output_path, data=None):
        report = data if data is not None else self.collect()

        monitor = report.get("monitor", {})
        ollama = report.get("ollama", {})
        pipeline = report.get("pipeline", {})
        cache = report.get("validation_cache", {})
        resources = report.get("resources", {})

        lines = [
            "NASA 3.0 PERFORMANCE REPORT",
            "Version: " + str(report.get("report_version")),
            "Generated: " + str(report.get("generated_at")),
            "",
            "PERFORMANCE MONITOR",
            "Available: " + str(monitor.get("available")),
            "Events: " + str(monitor.get("total_events", 0)),
            "Total seconds: " + str(monitor.get("total_seconds", 0)),
            "Average seconds: " + str(monitor.get("average_seconds", 0)),
            "",
            "OLLAMA",
            "Requests: " + str(ollama.get("total_requests", 0)),
            "Successful: " + str(ollama.get("successful_requests", 0)),
            "Failed: " + str(ollama.get("failed_requests", 0)),
            "Average seconds: " + str(
                ollama.get("average_elapsed_seconds", 0)
            ),
            "Max seconds: " + str(
                ollama.get("max_elapsed_seconds", 0)
            ),
            "Response tokens: " + str(
                ollama.get("total_response_tokens", 0)
            ),
            "",
            "PIPELINE",
            "Available: " + str(pipeline.get("available")),
            "Reports found: " + str(pipeline.get("reports_found", 0)),
            "",
            "VALIDATION CACHE",
            "Available: " + str(cache.get("available")),
            "Hits: " + str(cache.get("hits", 0)),
            "Misses: " + str(cache.get("misses", 0)),
            "Hit rate: " + str(
                cache.get("hit_rate_percent", 0)
            ) + "%",
            "",
            "SYSTEM RESOURCES",
            "Available: " + str(resources.get("available", False)),
            "Monitor version: " + str(resources.get("monitor_version")),
            "Samples: " + str(resources.get("samples_count", 0)),
            "CPU average: " + str(
                resources.get("cpu", {}).get("average_percent")
            ),
            "CPU peak: " + str(
                resources.get("cpu", {}).get("peak_percent")
            ),
            "RAM average: " + str(
                resources.get("memory", {}).get("average_percent")
            ),
            "RAM peak: " + str(
                resources.get("memory", {}).get("peak_percent")
            ),
            "Process average working set bytes: " + str(
                resources.get("process", {}).get(
                    "average_working_set_bytes"
                )
            ),
            "Process peak working set bytes: " + str(
                resources.get("process", {}).get(
                    "peak_working_set_bytes"
                )
            ),
            "Resource alerts: " + str(
                resources.get("alerts_count", 0)
            ),
        ]

        for alert_type, count in resources.get("alerts", {}).items():
            lines.append(
                "Resource alert {}: {}".format(alert_type, count)
            )

        for name, values in pipeline.get("stages", {}).items():
            lines.append(
                "Stage {}: average={}s runs={}".format(
                    name,
                    values.get("average_seconds", 0),
                    values.get("runs", 0),
                )
            )

        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        temporary = path.with_name(path.name + ".tmp")

        try:
            temporary.write_text(
                "\n".join(lines) + "\n",
                encoding="utf-8"
            )
            temporary.replace(path)

        finally:
            if temporary.exists():
                temporary.unlink()

        return path