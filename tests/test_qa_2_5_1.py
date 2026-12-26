import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from security.credential_exposure.analyzer import scan_paths
from security.credential_exposure.cli import _write_report


class TestQA251ReportIntegrity(unittest.TestCase):

    def test_01_report_counters_are_consistent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            valid = root / "valid.txt"
            unsupported = root / "binary.bin"
            missing = root / "missing.txt"

            valid.write_text("ordinary text", encoding="utf-8")
            unsupported.write_bytes(b"\x00\x01\x02")

            report = scan_paths([
                str(valid),
                str(unsupported),
                str(missing)
            ])

            self.assertEqual(
                report["files_scanned"],
                len(report["findings"]) * 0 + 1
            )
            self.assertEqual(
                report["files_skipped"],
                len(report["skipped"])
            )
            self.assertEqual(
                report["finding_count"],
                len(report["findings"])
            )
            self.assertEqual(report["files_considered"], 2)
            self.assertEqual(report["bytes_read"], valid.stat().st_size)

    def test_02_json_round_trip_preserves_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.txt"
            output = root / "reports" / "report.json"

            source.write_text("ordinary text", encoding="utf-8")
            report = scan_paths([str(source)])

            _write_report(output, report)

            saved = json.loads(
                output.read_text(encoding="utf-8")
            )

            self.assertEqual(saved, report)
            self.assertTrue(
                output.read_text(encoding="utf-8").endswith("\n")
            )

    def test_03_failed_replace_preserves_previous_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / "report.json"
            output.write_text(
                '{"previous": true}\n',
                encoding="utf-8"
            )

            with patch(
                "security.credential_exposure.cli.os.replace",
                side_effect=OSError("simulated replace failure")
            ):
                with self.assertRaises(OSError):
                    _write_report(output, {"new": True})

            saved = json.loads(
                output.read_text(encoding="utf-8")
            )

            self.assertEqual(saved, {"previous": True})

            leftovers = list(
                root.glob(".credential-report-*.tmp")
            )
            self.assertEqual(leftovers, [])

    def test_04_max_files_counters_are_consistent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            files = []
            for name in ("a.txt", "b.txt", "c.txt"):
                path = root / name
                path.write_text("ordinary text", encoding="utf-8")
                files.append(path)

            report = scan_paths(
                [str(path) for path in files],
                max_files=2
            )

            self.assertEqual(report["files_considered"], 2)
            self.assertEqual(report["files_scanned"], 2)
            self.assertEqual(report["files_skipped"], 1)
            self.assertEqual(
                report["files_skipped"],
                len(report["skipped"])
            )
            self.assertIn("max_files", report["limits_reached"])
            self.assertEqual(
                report["skipped"][0]["reason"],
                "max_files_limit"
            )

    def test_05_total_bytes_skips_large_file_and_scans_smaller_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            large = root / "a_large.txt"
            small1 = root / "b_small.txt"
            small2 = root / "c_small.txt"

            large.write_bytes(b"12345678")
            small1.write_bytes(b"123")
            small2.write_bytes(b"45")

            report = scan_paths(
                [
                    str(large),
                    str(small1),
                    str(small2)
                ],
                max_total_bytes=5
            )

            self.assertEqual(report["bytes_read"], 5)
            self.assertEqual(report["files_scanned"], 2)
            self.assertEqual(
                report["files_skipped"],
                len(report["skipped"])
            )
            self.assertIn("max_total_bytes", report["limits_reached"])
            self.assertEqual(
                report["skipped"][0]["reason"],
                "total_bytes_limit"
            )
            self.assertLessEqual(
                report["bytes_read"],
                report["limits"]["max_total_bytes"]
            )


if __name__ == "__main__":
    unittest.main()
