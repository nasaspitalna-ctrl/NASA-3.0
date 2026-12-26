import json
import sys
import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from security.credential_exposure.analyzer import (
    scan_text,
    scan_paths,
)
from security.credential_exposure import cli


class TestQA18Analyzer(unittest.TestCase):

    def test_01_positive_integer_limit(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "sample.txt"
            target.write_text("ordinary text", encoding="utf-8")

            report = scan_paths([str(target)], max_file_bytes=1024)

            self.assertEqual(report["files_scanned"], 1)

    def test_02_invalid_size_limits_rejected(self):
        invalid_values = [True, False, 1.5, "1024", None, 0, -1]

        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "sample.txt"
            target.write_text("ordinary text", encoding="utf-8")

            for value in invalid_values:
                with self.subTest(value=value):
                    with self.assertRaises(ValueError):
                        scan_paths([str(target)], max_file_bytes=value)

    def test_03_empty_input_returns_valid_report(self):
        report = scan_paths([])

        self.assertEqual(report["files_scanned"], 0)
        self.assertEqual(report["finding_count"], 0)
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["skipped"], [])

    def test_04_report_counters_are_consistent(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "sample.txt"
            target.write_text(
                'password = "NASA_QA18_SYNTHETIC_SECRET"',
                encoding="utf-8"
            )

            report = scan_paths([str(target)])

            self.assertEqual(
                report["finding_count"],
                len(report["findings"])
            )
            self.assertEqual(
                report["files_skipped"],
                len(report["skipped"])
            )
            self.assertEqual(report["files_scanned"], 1)

    def test_05_secret_is_not_serialized(self):
        secret = "NASA_QA18_SYNTHETIC_SECRET"

        findings = scan_text(
            'password = "' + secret + '"'
        )

        serialized = json.dumps(findings)

        self.assertNotIn(secret, serialized)
        self.assertIn("[REDACTED]", serialized)


class TestQA18CLI(unittest.TestCase):

    def test_06_cli_creates_valid_json(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "input.txt"
            output = Path(temp) / "report.json"

            source.write_text(
                'password = "NASA_QA18_SYNTHETIC_SECRET"',
                encoding="utf-8"
            )

            with patch.object(
                sys,
                "argv",
                [
                    "credential_exposure",
                    str(source),
                    "--out",
                    str(output)
                ]
            ):
                cli.main()

            self.assertTrue(output.is_file())

            report = json.loads(
                output.read_text(encoding="utf-8")
            )

            self.assertEqual(report["files_scanned"], 1)
            self.assertNotIn(
                "NASA_QA18_SYNTHETIC_SECRET",
                output.read_text(encoding="utf-8")
            )

    def test_07_cli_rejects_input_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "input.txt"
            original = "NASA_QA18_ORIGINAL_CONTENT"

            source.write_text(original, encoding="utf-8")

            with patch.object(
                sys,
                "argv",
                [
                    "credential_exposure",
                    str(source),
                    "--out",
                    str(source)
                ]
            ):
                with self.assertRaises(SystemExit) as result:
                    cli.main()

            self.assertEqual(result.exception.code, 2)
            self.assertEqual(
                source.read_text(encoding="utf-8"),
                original
            )

    def test_08_cli_rejects_output_inside_input_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            source_dir = Path(temp) / "input"
            source_dir.mkdir()

            source = source_dir / "sample.txt"
            source.write_text("ordinary text", encoding="utf-8")

            output = source_dir / "report.json"

            with patch.object(
                sys,
                "argv",
                [
                    "credential_exposure",
                    str(source_dir),
                    "--out",
                    str(output)
                ]
            ):
                with self.assertRaises(SystemExit) as result:
                    cli.main()

            self.assertEqual(result.exception.code, 2)
            self.assertFalse(output.exists())

    def test_09_failed_replace_preserves_existing_report(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "report.json"
            original = '{"status": "original"}'

            output.write_text(original, encoding="utf-8")

            report = {"status": "replacement"}

            with patch.object(
                cli.os,
                "replace",
                side_effect=OSError("Synthetic replace failure")
            ):
                with self.assertRaises(OSError):
                    cli._write_report(output, report)

            self.assertEqual(
                output.read_text(encoding="utf-8"),
                original
            )

            leftovers = list(
                Path(temp).glob(".credential-report-*.tmp")
            )

            self.assertEqual(leftovers, [])

    def test_10_successful_replace_produces_valid_json(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "report.json"

            cli._write_report(
                output,
                {"status": "success", "count": 3}
            )

            data = json.loads(
                output.read_text(encoding="utf-8")
            )

            self.assertEqual(data["status"], "success")
            self.assertEqual(data["count"], 3)


if __name__ == "__main__":
    unittest.main()
