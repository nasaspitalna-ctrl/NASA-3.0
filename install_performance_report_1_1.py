from pathlib import Path
import sys

path = Path(sys.argv[1])
content = path.read_text(encoding="utf-8-sig")

replacements = [
    (
        '    VERSION = "1.0"',
        '    VERSION = "1.1"',
        1,
    ),
    (
        '''        validation_cache=None,
    ):
        self.monitor = monitor''',
        '''        validation_cache=None,
        resource_history=None,
    ):
        self.monitor = monitor''',
        1,
    ),
    (
        '''        self.validation_cache = validation_cache

    @staticmethod
    def _safe_number(value):''',
        '''        self.validation_cache = validation_cache
        self.resource_history = (
            Path(resource_history)
            if resource_history is not None else None
        )

    @staticmethod
    def _safe_number(value):''',
        1,
    ),
    (
        '''    def collect(self):
        return {
            "report_version": self.VERSION,''',
        '''    def _resource_stats(self):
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
            "report_version": self.VERSION,''',
        1,
    ),
    (
        '''            "validation_cache": self._cache_stats(),
        }''',
        '''            "validation_cache": self._cache_stats(),
            "resources": self._resource_stats(),
        }''',
        1,
    ),
    (
        '''        cache = report.get("validation_cache", {})

        lines = [''',
        '''        cache = report.get("validation_cache", {})
        resources = report.get("resources", {})

        lines = [''',
        1,
    ),
    (
        '''            ) + "%",
        ]

        for name, values in pipeline.get("stages", {}).items():''',
        '''            ) + "%",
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

        for name, values in pipeline.get("stages", {}).items():''',
        1,
    ),
]

for old, new, expected in replacements:
    count = content.count(old)
    if count != expected:
        raise RuntimeError(
            "Patch anchor mismatch: expected {}, found {}: {}".format(
                expected, count, old[:100]
            )
        )
    content = content.replace(old, new, expected)

path.write_text(content, encoding="utf-8", newline="\n")
print("PERFORMANCE REPORT 1.1 PATCH APPLIED")