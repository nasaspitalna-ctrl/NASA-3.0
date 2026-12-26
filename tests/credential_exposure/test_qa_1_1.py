import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from security.credential_exposure.analyzer import scan_text, scan_paths


class CredentialAnalyzerQA11(unittest.TestCase):

    def test_01_password_detection(self):
        findings = scan_text('{"password":"SyntheticPassword987"}')
        self.assertTrue(any(x["type"] == "PASSWORD_FIELD" for x in findings))

    def test_02_access_token_detection(self):
        findings = scan_text('access_token=SyntheticAccessToken987654')
        self.assertTrue(any(x["type"] == "ACCESS_TOKEN_FIELD" for x in findings))

    def test_03_refresh_token_detection(self):
        findings = scan_text('refresh_token=SyntheticRefreshToken987654')
        self.assertTrue(any(x["type"] == "REFRESH_TOKEN_FIELD" for x in findings))

    def test_04_api_key_detection(self):
        findings = scan_text('api_key=SyntheticApiKey987654')
        self.assertTrue(any(x["type"] == "API_KEY_FIELD" for x in findings))

    def test_05_authorization_header_detection(self):
        findings = scan_text('Authorization: Bearer SyntheticBearerToken987654')
        self.assertTrue(any(x["type"] == "AUTH_HEADER" for x in findings))

    def test_06_original_secret_not_in_findings(self):
        secret = "SyntheticPassword987"
        findings = scan_text('password="' + secret + '"')
        self.assertNotIn(secret, json.dumps(findings))

    def test_07_secret_fragments_not_in_preview(self):
        secret = "SyntheticPassword987"
        findings = scan_text('password="' + secret + '"')
        self.assertTrue(findings)
        preview = findings[0]["masked_preview"]

        # Strict concealment requirement:
        # preview must not disclose the original prefix or suffix.
        self.assertNotIn(secret[:2], preview)
        self.assertNotIn(secret[-2:], preview)

    def test_08_placeholder_ignored(self):
        findings = scan_text('{"api_key":"your_token"}')
        self.assertEqual(findings, [])

    def test_09_metadata_does_not_store_secret(self):
        findings = scan_text('password="SyntheticPassword987"')
        self.assertTrue(findings)
        for finding in findings:
            self.assertIs(finding["secret_value_saved"], False)
            self.assertNotIn("secret_value", finding)

    def test_10_scan_paths_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "fixture.json"
            source.write_text(
                '{"password":"SyntheticPassword987"}',
                encoding="utf-8"
            )

            report = scan_paths([str(source)])

            self.assertEqual(report["files_scanned"], 1)
            self.assertGreaterEqual(report["finding_count"], 1)
            self.assertNotIn(
                "SyntheticPassword987",
                json.dumps(report)
            )

    def test_11_oversized_file_skipped(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "large.txt"
            source.write_text("A" * 100, encoding="utf-8")

            report = scan_paths([str(source)], max_file_bytes=10)

            self.assertEqual(report["files_scanned"], 0)
            self.assertEqual(report["files_skipped"], 1)
            self.assertEqual(
                report["skipped"][0]["reason"],
                "file_too_large"
            )

    def test_12_unsupported_file_skipped(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "fixture.bin"
            source.write_bytes(b"synthetic test data")

            report = scan_paths([str(source)])

            self.assertEqual(report["files_scanned"], 0)
            self.assertEqual(report["files_skipped"], 1)

    def test_13_cli_report_does_not_contain_secret(self):
        root = Path(__file__).resolve().parents[2]

        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            source = folder / "fixture.json"
            output = folder / "report.json"
            secret = "SyntheticPassword987"

            source.write_text(
                '{"password":"' + secret + '"}',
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
            self.assertTrue(output.exists())
            self.assertNotIn(secret, output.read_text(encoding="utf-8"))
            self.assertNotIn(secret, result.stdout)

    def test_14_cli_refuses_to_overwrite_input(self):
        root = Path(__file__).resolve().parents[2]

        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "fixture.json"
            original = '{"password":"SyntheticPassword987"}'

            source.write_text(original, encoding="utf-8")

            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "security.credential_exposure.cli",
                    str(source),
                    "--out",
                    str(source)
                ],
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=30
            )

            # The input must remain unchanged.
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(
                source.read_text(encoding="utf-8"),
                original
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
