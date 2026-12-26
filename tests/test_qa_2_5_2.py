import tempfile
import unittest
from pathlib import Path

from security.credential_exposure.analyzer import scan_paths


class TestQA252ReportConsistency(unittest.TestCase):

    def test_01_same_filename_in_different_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first = root / "one" / "config.txt"
            second = root / "two" / "config.txt"

            first.parent.mkdir()
            second.parent.mkdir()
            first.write_text("ordinary text one", encoding="utf-8")
            second.write_text("ordinary text two", encoding="utf-8")

            report = scan_paths([str(first), str(second)])

            self.assertEqual(report["files_scanned"], 2)
            self.assertEqual(report["files_considered"], 2)
            self.assertEqual(report["files_skipped"], 0)
            self.assertEqual(
                report["bytes_read"],
                first.stat().st_size + second.stat().st_size
            )

    def test_02_duplicate_input_path_is_counted_once(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "config.txt"
            source.write_text("ordinary text", encoding="utf-8")

            report = scan_paths([
                str(source),
                str(source),
                str(source)
            ])

            self.assertEqual(report["files_scanned"], 1)
            self.assertEqual(report["files_considered"], 1)
            self.assertEqual(report["files_skipped"], 0)
            self.assertEqual(report["bytes_read"], source.stat().st_size)

    def test_03_empty_input_produces_consistent_empty_report(self):
        report = scan_paths([])

        self.assertEqual(report["files_scanned"], 0)
        self.assertEqual(report["files_skipped"], 0)
        self.assertEqual(report["finding_count"], 0)
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["skipped"], [])
        self.assertEqual(report["bytes_read"], 0)
        self.assertEqual(report["files_considered"], 0)
        self.assertEqual(report["limits_reached"], [])

    def test_04_zero_max_findings_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "config.txt"
            source.write_text("ordinary text", encoding="utf-8")

            with self.assertRaisesRegex(
                ValueError,
                "max_findings must be a positive integer"
            ):
                scan_paths(
                    [str(source)],
                    max_findings=0
                )

    def test_05_read_error_is_reflected_in_report_counters(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            broken = root / "broken.txt"
            valid = root / "valid.txt"

            broken.write_text("ordinary text", encoding="utf-8")
            valid.write_text("another ordinary text", encoding="utf-8")

            from unittest.mock import patch

            original_open = Path.open

            def controlled_open(path, *args, **kwargs):
                if path == broken and args and args[0] == "rb":
                    raise PermissionError("simulated read denial")
                return original_open(path, *args, **kwargs)

            with patch.object(Path, "open", controlled_open):
                report = scan_paths([str(broken), str(valid)])

            self.assertEqual(report["files_scanned"], 1)
            self.assertEqual(report["files_skipped"], 1)
            self.assertEqual(report["files_skipped"], len(report["skipped"]))
            self.assertEqual(report["files_considered"], 2)
            self.assertEqual(report["bytes_read"], valid.stat().st_size)
            self.assertEqual(
                report["skipped"][0]["reason"],
                "PermissionError"
            )


if __name__ == "__main__":
    unittest.main()
