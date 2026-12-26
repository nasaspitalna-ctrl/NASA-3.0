import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quality.project_validator import ProjectValidator
from performance.performance_monitor import PerformanceMonitor
from performance.performance_report import PerformanceReport


def main():
    with tempfile.TemporaryDirectory(prefix="nasa_cache_test_") as temp:
        project = Path(temp)

        source = project / "sample.py"
        source.write_text(
            "def add(a, b):\n    return a + b\n",
            encoding="utf-8"
        )

        validator = ProjectValidator()
        planned_files = ["sample.py"]

        print("=== FIRST VALIDATION ===")
        first = validator.validate(project, planned_files)
        print("Valid:", first.get("valid"))
        print("Cache:", first.get("cache_status", "not reported"))

        print("\n=== SECOND VALIDATION ===")
        second = validator.validate(project, planned_files)
        print("Valid:", second.get("valid"))
        print("Cache:", second.get("cache_status", "not reported"))

        cache_stats = validator.cache.stats()

        print("\n=== REAL CACHE STATISTICS ===")
        for key, value in cache_stats.items():
            print("{}: {}".format(key, value))

        monitor = PerformanceMonitor(
            log_path=ROOT / "logs" / "performance" / "component_timings.jsonl"
        )

        reporter = PerformanceReport(
            monitor=monitor,
            ollama_log=ROOT / "logs" / "performance" / "ollama_profiles.jsonl",
            pipeline_report_dir=ROOT / "logs" / "integration_reports",
            validation_cache=validator.cache,
        )

        output = ROOT / "logs" / "performance" / "reports"
        reporter.export_json(output / "nasa_performance_report.json")
        reporter.export_text(output / "nasa_performance_report.txt")

        print("\n=== CACHE REPORT CONNECTION ===")
        report = reporter.collect()
        print(report["validation_cache"])

        if not first.get("valid") or not second.get("valid"):
            raise RuntimeError("Project validation failed.")

        if cache_stats.get("hits", 0) < 1:
            raise RuntimeError("Expected at least one cache hit.")

        print("\nVALIDATION CACHE BENCHMARK: PASS")
        print("PERFORMANCE REPORT UPDATE: PASS")


if __name__ == "__main__":
    main()