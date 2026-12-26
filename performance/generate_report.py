import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from performance.performance_monitor import PerformanceMonitor
from performance.performance_report import PerformanceReport


monitor = PerformanceMonitor(
    log_path=ROOT / "logs" / "performance" / "component_timings.jsonl"
)

reporter = PerformanceReport(
    monitor=monitor,
    ollama_log=ROOT / "logs" / "performance" / "ollama_profiles.jsonl",
    pipeline_report_dir=ROOT / "logs" / "integration_reports",
)

output_dir = ROOT / "logs" / "performance" / "reports"

json_path = reporter.export_json(
    output_dir / "nasa_performance_report.json"
)

text_path = reporter.export_text(
    output_dir / "nasa_performance_report.txt"
)

data = reporter.collect()

print("\n=== NASA PERFORMANCE REPORT 1.0 ===")
print("Monitor events:", data["monitor"].get("total_events", 0))
print("Ollama requests:", data["ollama"].get("total_requests", 0))
print("Pipeline reports:", data["pipeline"].get("reports_found", 0))
print("Pipeline stages:", len(data["pipeline"].get("stages", {})))

print("\nJSON:", json_path)
print("TEXT:", text_path)
print("\nREPORT GENERATION: SUCCESS")