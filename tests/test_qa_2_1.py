import inspect
import json
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path

from security.credential_exposure.analyzer import scan_paths


class TestQA21AggregateLimits(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_01_one_thousand_small_files(self):
        folder = self.root / "many_files"
        folder.mkdir()

        for index in range(1000):
            (folder / "file_{:04d}.txt".format(index)).write_text(
                "ordinary synthetic content\n",
                encoding="utf-8"
            )

        report = scan_paths([str(folder)])

        self.assertEqual(report["files_scanned"], 1000)
        self.assertEqual(report["files_skipped"], 0)

        print(
            "\nQA21 FILE COUNT: scanned={}, findings={}".format(
                report["files_scanned"],
                report["finding_count"]
            )
        )

    def test_02_aggregate_data_volume(self):
        folder = self.root / "aggregate"
        folder.mkdir()

        file_count = 100
        bytes_per_file = 10_240

        for index in range(file_count):
            target = folder / "data_{:03d}.txt".format(index)
            target.write_bytes(b"A" * bytes_per_file)

        expected_total = file_count * bytes_per_file
        report = scan_paths([str(folder)])

        self.assertEqual(report["files_scanned"], file_count)
        self.assertEqual(report["files_skipped"], 0)

        print(
            "\nQA21 AGGREGATE DATA: files={}, input_bytes={}".format(
                report["files_scanned"],
                expected_total
            )
        )

    def test_03_one_thousand_findings(self):
        target = self.root / "many_findings.txt"

        content = "\n".join(
            "password=synthetic_qa_value_{:05d}".format(index)
            for index in range(1000)
        )

        target.write_text(content, encoding="utf-8")
        report = scan_paths([str(target)])

        self.assertEqual(report["finding_count"], 1000)

        serialized = json.dumps(report)
        self.assertNotIn("synthetic_qa_value_", serialized)

        print(
            "\nQA21 FINDINGS: {}".format(report["finding_count"])
        )

    def test_04_combined_workload_metrics(self):
        folder = self.root / "combined"
        folder.mkdir()

        for index in range(200):
            (folder / "item_{:03d}.txt".format(index)).write_text(
                "username=synthetic_user\nordinary content\n" * 10,
                encoding="utf-8"
            )

        tracemalloc.start()
        started = time.perf_counter()

        report = scan_paths([str(folder)])

        elapsed = time.perf_counter() - started
        current_memory, peak_memory = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.assertEqual(report["files_scanned"], 200)
        self.assertEqual(report["finding_count"], 2000)
        self.assertGreater(peak_memory, 0)

        print(
            "\nQA21 METRICS: elapsed={:.4f}s, "
            "current_memory={} bytes, peak_memory={} bytes".format(
                elapsed,
                current_memory,
                peak_memory
            )
        )

    def test_05_aggregate_limit_capability_audit(self):
        parameters = inspect.signature(scan_paths).parameters

        expected_limits = {
            "max_file_bytes",
            "max_files",
            "max_total_bytes",
            "max_findings",
        }

        present = sorted(expected_limits.intersection(parameters))
        missing = sorted(expected_limits.difference(parameters))

        print("\nQA21 LIMIT CAPABILITY AUDIT")
        print("AVAILABLE PARAMETERS: {}".format(
            ", ".join(present) if present else "none"
        ))
        print("MISSING PARAMETERS: {}".format(
            ", ".join(missing) if missing else "none"
        ))

        self.assertIn("max_file_bytes", parameters)

        if missing:
            print(
                "[GAP] Aggregate limits are not exposed by scan_paths."
            )
        else:
            print("[PASS] All expected limit parameters are exposed.")

    def test_06_report_counter_integrity(self):
        folder = self.root / "counter_test"
        folder.mkdir()

        for index in range(25):
            (folder / "valid_{:02d}.txt".format(index)).write_text(
                "username=synthetic_user\n",
                encoding="utf-8"
            )

        (folder / "ignored.bin").write_bytes(b"\x00\x01\x02")

        report = scan_paths([str(folder)])

        self.assertEqual(report["files_scanned"], 25)
        self.assertEqual(report["files_skipped"], 1)
        self.assertEqual(
            report["files_scanned"] + report["files_skipped"],
            26
        )

        print(
            "\nQA21 COUNTERS: scanned={}, skipped={}, findings={}".format(
                report["files_scanned"],
                report["files_skipped"],
                report["finding_count"]
            )
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
