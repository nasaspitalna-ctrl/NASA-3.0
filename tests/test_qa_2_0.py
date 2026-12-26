import json
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path

from security.credential_exposure.analyzer import scan_paths


class TestQA20ResourceLimits(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_01_many_small_files(self):
        folder = self.root / "many"
        folder.mkdir()

        for index in range(300):
            (folder / ("file_{:04d}.txt".format(index))).write_text(
                "ordinary test content\n",
                encoding="utf-8"
            )

        report = scan_paths([str(folder)])

        self.assertEqual(report["files_scanned"], 300)
        self.assertEqual(report["files_skipped"], 0)

    def test_02_exact_size_boundary(self):
        target = self.root / "exact.txt"
        target.write_bytes(b"A" * 1024)

        report = scan_paths([str(target)], max_file_bytes=1024)

        self.assertEqual(report["files_scanned"], 1)
        self.assertEqual(report["files_skipped"], 0)

    def test_03_one_byte_over_limit(self):
        target = self.root / "oversized.txt"
        target.write_bytes(b"A" * 1025)

        report = scan_paths([str(target)], max_file_bytes=1024)

        self.assertEqual(report["files_scanned"], 0)
        self.assertEqual(report["files_skipped"], 1)
        self.assertEqual(
            report["skipped"][0]["reason"],
            "file_too_large"
        )

    def test_04_deep_directory_tree(self):
        current = self.root

        for index in range(20):
            current = current / ("level_" + str(index))
            current.mkdir()

        target = current / "deep.txt"
        target.write_text("ordinary content", encoding="utf-8")

        report = scan_paths([str(self.root)])

        self.assertEqual(report["files_scanned"], 1)

    def test_05_long_line_with_bounded_file_size(self):
        target = self.root / "long_line.txt"
        target.write_text("A" * 500_000, encoding="utf-8")

        report = scan_paths([str(target)], max_file_bytes=600_000)

        self.assertEqual(report["files_scanned"], 1)
        self.assertEqual(report["finding_count"], 0)

    def test_06_many_pattern_matches(self):
        target = self.root / "many_matches.txt"

        content = "\n".join(
            "password=synthetic_test_value_{:04d}".format(index)
            for index in range(500)
        )

        target.write_text(content, encoding="utf-8")

        report = scan_paths([str(target)])

        self.assertEqual(report["finding_count"], 500)

        serialized = json.dumps(report)
        self.assertNotIn("synthetic_test_value_", serialized)
        self.assertNotIn("synthetic_test_value_0001", serialized)

    def test_07_scan_time_and_memory_are_measurable(self):
        folder = self.root / "measurement"
        folder.mkdir()

        for index in range(100):
            (folder / ("sample_{:03d}.txt".format(index))).write_text(
                "ordinary content " * 100,
                encoding="utf-8"
            )

        tracemalloc.start()
        started = time.perf_counter()

        report = scan_paths([str(folder)])

        elapsed = time.perf_counter() - started
        current_memory, peak_memory = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        self.assertEqual(report["files_scanned"], 100)
        self.assertGreaterEqual(elapsed, 0)
        self.assertGreater(peak_memory, 0)

        print(
            "\nQA20 METRICS: elapsed={:.4f}s, "
            "current_memory={} bytes, peak_memory={} bytes".format(
                elapsed,
                current_memory,
                peak_memory
            )
        )

    def test_08_report_structure_under_load(self):
        folder = self.root / "report_test"
        folder.mkdir()

        for index in range(50):
            (folder / ("item_{:03d}.txt".format(index))).write_text(
                "username=test_user\n",
                encoding="utf-8"
            )

        report = scan_paths([str(folder)])

        self.assertEqual(report["files_scanned"], 50)
        self.assertEqual(
            report["files_scanned"] + report["files_skipped"],
            50
        )

        self.assertIn("findings", report)
        self.assertIn("limitations", report)
        self.assertEqual(report["version"], "1.2.0")


if __name__ == "__main__":
    unittest.main(verbosity=2)
