import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from security.credential_exposure.analyzer import scan_text, scan_paths


class CredentialAnalyzerQA12(unittest.TestCase):

    def test_01_unicode_secret_detection(self):
        findings = scan_text('password="ТестовыйПароль987"')
        self.assertTrue(findings)
        self.assertEqual(findings[0]["masked_preview"], "[REDACTED]")

    def test_02_multiline_detection(self):
        text = (
            'ordinary text\n'
            'password="SyntheticPassword987"\n'
            'more ordinary text'
        )
        findings = scan_text(text)
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["line"], 2)

    def test_03_empty_text(self):
        self.assertEqual(scan_text(""), [])

    def test_04_no_findings_report(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "clean.txt"
            source.write_text("ordinary documentation", encoding="utf-8")

            report = scan_paths([str(source)])

            self.assertEqual(report["finding_count"], 0)
            self.assertEqual(report["files_scanned"], 1)
            self.assertEqual(report["findings"], [])

    def test_05_missing_path_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            missing = Path(temp) / "does_not_exist.txt"
            report = scan_paths([str(missing)])

            self.assertEqual(report["files_scanned"], 0)
            self.assertEqual(report["files_skipped"], 1)
            self.assertEqual(
                report["skipped"][0]["reason"],
                "not_found"
            )

    def test_06_invalid_size_limit_rejected(self):
        with self.assertRaises(ValueError):
            scan_paths([], max_file_bytes=0)

        with self.assertRaises(ValueError):
            scan_paths([], max_file_bytes=-1)

    def test_07_repeated_input_path_not_duplicated(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "fixture.txt"
            source.write_text(
                'password="SyntheticPassword987"',
                encoding="utf-8"
            )

            report = scan_paths([str(source), str(source)])

            self.assertEqual(report["files_scanned"], 1)
            self.assertEqual(report["finding_count"], 1)

    def test_08_report_contains_no_absolute_path(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "fixture.txt"
            source.write_text(
                'password="SyntheticPassword987"',
                encoding="utf-8"
            )

            report = scan_paths([str(source)])
            serialized = json.dumps(report)

            self.assertNotIn(str(Path(temp)), serialized)
            self.assertEqual(
                report["findings"][0]["source"],
                source.name
            )

    def test_09_report_is_valid_json(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "fixture.json"
            source.write_text(
                '{"password":"SyntheticPassword987"}',
                encoding="utf-8"
            )

            report = scan_paths([str(source)])
            restored = json.loads(json.dumps(report))

            self.assertEqual(
                restored["finding_count"],
                report["finding_count"]
            )

    def test_10_cli_rejects_output_inside_input_directory(self):
        root = Path(__file__).resolve().parents[2]

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder / "fixture.txt"
            output = folder / "report.json"

            source.write_text("ordinary text", encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "security.credential_exposure.cli",
                    str(folder),
                    "--out",
                    str(output)
                ],
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=30
            )

            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(output.exists())

    def test_11_cli_missing_arguments(self):
        root = Path(__file__).resolve().parents[2]

        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "security.credential_exposure.cli"
            ],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=30
        )

        self.assertNotEqual(result.returncode, 0)

    def test_12_cli_report_is_valid_json(self):
        root = Path(__file__).resolve().parents[2]

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder / "fixture.json"
            output = folder / "report.json"

            source.write_text(
                '{"password":"SyntheticPassword987"}',
                encoding="utf-8"
            )

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "security.credential_exposure.cli",
                    str(source),
                    "--out",
                    str(output)
                ],
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=30
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            parsed = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(parsed["version"], "1.1.0")
            self.assertGreater(parsed["finding_count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
