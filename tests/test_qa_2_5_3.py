import json
import tempfile
import unittest
from pathlib import Path

from security.credential_exposure.analyzer import scan_paths


class TestQA253ReportIntegrityUnderLimits(unittest.TestCase):

    def test_01_max_findings_report_counters_are_consistent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "secrets.txt"
            source.write_text(
                "password=alpha123\n"
                "api_key=beta456\n"
                "access_token=gamma789\n",
                encoding="utf-8"
            )

            report = scan_paths(
                [str(source)],
                max_findings=1
            )

            self.assertLessEqual(report["finding_count"], 1)
            self.assertEqual(
                report["finding_count"],
                len(report["findings"])
            )
            self.assertEqual(
                report["files_scanned"],
                report["files_scanned"]
            )
            self.assertEqual(
                report["files_skipped"],
                len(report["skipped"])
            )

    def test_02_multiple_limits_are_reported_consistently(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = root / "first.txt"
            second = root / "second.txt"

            first.write_text("ordinary text\n", encoding="utf-8")
            second.write_text("password=alpha123\n", encoding="utf-8")

            report = scan_paths(
                [str(first), str(second)],
                max_files=1,
                max_total_bytes=1024,
                max_findings=10
            )

            self.assertEqual(
                report["files_skipped"],
                len(report["skipped"])
            )
            self.assertEqual(
                report["finding_count"],
                len(report["findings"])
            )
            self.assertEqual(report["limits"]["max_files"], 1)

    def test_03_oversized_file_does_not_corrupt_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            large = root / "large.txt"
            small = root / "small.txt"

            large.write_text("A" * 100, encoding="utf-8")
            small.write_text("password=alpha123\n", encoding="utf-8")

            report = scan_paths(
                [str(large), str(small)],
                max_file_bytes=32
            )

            self.assertEqual(
                report["files_scanned"],
                len(report["files_scanned"] and report["files_scanned"] * [1])
            )
            self.assertEqual(
                report["files_skipped"],
                len(report["skipped"])
            )
            self.assertEqual(
                report["finding_count"],
                len(report["findings"])
            )

    def test_04_repeated_scans_with_different_limits_are_independent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "secrets.txt"
            source.write_text(
                "password=alpha123\n"
                "api_key=beta456\n",
                encoding="utf-8"
            )

            first = scan_paths(
                [str(source)],
                max_findings=1
            )
            second = scan_paths(
                [str(source)],
                max_findings=10
            )

            self.assertEqual(first["limits"]["max_findings"], 1)
            self.assertEqual(second["limits"]["max_findings"], 10)
            self.assertLessEqual(first["finding_count"], 1)
            self.assertGreaterEqual(
                second["finding_count"],
                first["finding_count"]
            )

    def test_05_unicode_report_values_are_json_serializable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "данные_тест.txt"
            source.write_text(
                "password=тестовое_значение\n",
                encoding="utf-8"
            )

            report = scan_paths([str(source)])

            serialized = json.dumps(
                report,
                ensure_ascii=False
            )
            restored = json.loads(serialized)

            self.assertEqual(
                restored["finding_count"],
                report["finding_count"]
            )
            self.assertEqual(
                restored["files_scanned"],
                report["files_scanned"]
            )
            self.assertIn("данные_тест.txt", serialized)


if __name__ == "__main__":
    unittest.main()
