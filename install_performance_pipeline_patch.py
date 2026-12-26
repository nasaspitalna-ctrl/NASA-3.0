import hashlib
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "development" / "development_pipeline.py"
BACKUP_DIR = ROOT / "backups" / "before_performance_1_0"
EXPECTED_HASH = "3BAA7DE27DA242278B836D7FC58ECD7CF7A8E75FD43CF17B1639E16B981C684B"

def sha256(data):
    return hashlib.sha256(data).hexdigest().upper()

def replace_once(source, old, new, label):
    count = source.count(old)
    expected = 2 if label == "initial validation" else 1
    if count != expected:
        raise RuntimeError(
            f"{label}: expected {expected} anchor(s), found {count}"
        )
    return source.replace(old, new, 1)

def main():
    original = TARGET.read_bytes()
    original_hash = sha256(original)

    if original_hash != EXPECTED_HASH:
        current = TARGET.read_text(encoding="utf-8-sig")
        if (
            "from performance.performance_monitor import PerformanceMonitor" in current
            and "def _timed_call(" in current
        ):
            print("PATCH ALREADY INSTALLED")
            return 0
        raise RuntimeError(f"Source hash mismatch: {original_hash}")

    backup = BACKUP_DIR / "development_pipeline.py"
    if not backup.is_file() or sha256(backup.read_bytes()) != EXPECTED_HASH:
        raise RuntimeError("Verified original backup missing or invalid.")

    source = original.decode("utf-8-sig")

    source = replace_once(
        source, "import tempfile\n",
        "import tempfile\nimport time\n", "time import"
    )
    source = replace_once(
        source,
        "from quality.test_runner import TestRunner\n",
        "from quality.test_runner import TestRunner\n"
        "from performance.performance_monitor import PerformanceMonitor\n",
        "monitor import"
    )
    source = replace_once(
        source, "        max_repair_files=2\n    ):",
        "        max_repair_files=2,\n        performance_monitor=None\n    ):",
        "constructor parameter"
    )
    source = replace_once(
        source, "        self.max_repair_files = max_repair_files\n",
        "        self.max_repair_files = max_repair_files\n"
        "        self.performance_monitor = (\n"
        "            performance_monitor if performance_monitor is not None\n"
        "            else PerformanceMonitor()\n"
        "        )\n",
        "monitor initialization"
    )

    helper = '''    def _timed_call(self, report, operation, func, *args, **kwargs):
        started = time.perf_counter()
        status = "success"
        try:
            return func(*args, **kwargs)
        except Exception:
            status = "error"
            raise
        finally:
            elapsed = time.perf_counter() - started
            performance = report.setdefault("performance", {})
            performance.setdefault("stages", {})[operation] = round(elapsed, 6)
            try:
                self.performance_monitor.record(
                    "DevelopmentPipeline", operation, elapsed, status=status
                )
            except Exception as telemetry_error:
                performance.setdefault("telemetry_errors", []).append(
                    str(telemetry_error)
                )

'''
    source = replace_once(
        source, "    def run(\n", helper + "    def run(\n",
        "timing helper"
    )

    source = replace_once(
        source,
        '            "quality_summary": None,\n            "repairs": [],\n',
        '            "quality_summary": None,\n'
        '            "performance": {"stages": {}, "total_seconds": None},\n'
        '            "repairs": [],\n',
        "report field"
    )
    source = replace_once(
        source, "        report = {\n",
        "        pipeline_started = time.perf_counter()\n        report = {\n",
        "total timer"
    )

    replacements = [
        (
            "            analysis = self.analyzer.analyze(\n",
            '            analysis = self._timed_call(\n'
            '                report, "analysis", self.analyzer.analyze,\n',
            "analysis"
        ),
        (
            "            generation = self.generator.generate(\n",
            '            generation = self._timed_call(\n'
            '                report, "generation", self.generator.generate,\n',
            "generation"
        ),
        (
            "            validation = self.validator.validate(stage, planned_files)\n",
            '            validation = self._timed_call(\n'
            '                report, "project_validation_initial",\n'
            '                self.validator.validate, stage, planned_files\n'
            '            )\n',
            "initial validation"
        ),
        (
            "                    repair = self.repair_engine.repair_file(\n",
            '                    repair = self._timed_call(\n'
            '                        report, "repair:" + relative_path,\n'
            '                        self.repair_engine.repair_file,\n',
            "repair"
        ),
        (
            "                    validation = self.validator.validate(stage, planned_files)\n",
            '                    validation = self._timed_call(\n'
            '                        report, "project_validation_after_repair",\n'
            '                        self.validator.validate, stage, planned_files\n'
            '                    )\n',
            "post-repair validation"
        ),
        (
            "            integration = self.integration_validator.validate(stage, planned_files)\n",
            '            integration = self._timed_call(\n'
            '                report, "integration_validation",\n'
            '                self.integration_validator.validate, stage, planned_files\n'
            '            )\n',
            "integration validation"
        ),
        (
            "            test_result = self.test_runner.run(\n",
            '            test_result = self._timed_call(\n'
            '                report, "test_execution", self.test_runner.run,\n',
            "test execution"
        ),
    ]

    for old, new, label in replacements:
        source = replace_once(source, old, new, label)

    source = replace_once(
        source,
        '            report["finished_at"] = self._utc_timestamp()\n',
        '            total_elapsed = time.perf_counter() - pipeline_started\n'
        '            report["performance"]["total_seconds"] = round(total_elapsed, 6)\n'
        '            try:\n'
        '                self.performance_monitor.record(\n'
        '                    "DevelopmentPipeline", "total", total_elapsed,\n'
        '                    status=("success" if report.get("status") == "success" else "error")\n'
        '                )\n'
        '            except Exception as telemetry_error:\n'
        '                report["performance"].setdefault("telemetry_errors", []).append(\n'
        '                    str(telemetry_error)\n'
        '                )\n'
        '            report["finished_at"] = self._utc_timestamp()\n',
        "total timing"
    )

    compile(source, str(TARGET), "exec")

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    patch_backup = BACKUP_DIR / (
        "development_pipeline.py.performance_"
        + datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".bak"
    )
    with patch_backup.open("xb") as handle:
        handle.write(original)
        handle.flush()
        os.fsync(handle.fileno())

    if sha256(patch_backup.read_bytes()) != EXPECTED_HASH:
        raise RuntimeError("New backup verification failed.")

    temp_path = None
    try:
        fd, name = tempfile.mkstemp(
            prefix=".development_pipeline_", suffix=".tmp",
            dir=str(TARGET.parent)
        )
        temp_path = Path(name)
        with os.fdopen(fd, "wb") as handle:
            handle.write(source.encode("utf-8"))
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, TARGET)
        temp_path = None
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()

    print("PERFORMANCE PIPELINE PATCH INSTALLED")
    print("Pipeline version preserved: 1.2")
    print(f"Original SHA256: {original_hash}")
    print(f"Installed SHA256: {sha256(TARGET.read_bytes())}")
    print(f"Backup: {patch_backup}")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"INSTALLATION FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1)