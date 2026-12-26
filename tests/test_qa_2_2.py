import tempfile
import unittest
from pathlib import Path

from security.credential_exposure.analyzer import (
    scan_text,
    scan_paths,
)


class TestQA22AggregateLimits(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_01_default_limits_are_reported(self):
        report = scan_paths([])

        self.assertEqual(report["version"], "1.2.0")
        self.assertEqual(report["limits"]["max_files"], 10000)
        self.assertEqual(report["limits"]["max_total_bytes"], 100 * 1024 * 1024)
        self.assertEqual(report["limits"]["max_findings"], 10000)
        self.assertEqual(report["limits"]["max_file_bytes"], 2000000)

    def test_02_max_files_boundary(self):
        for index in range(3):
            (self.root / "file_{}.txt".format(index)).write_text(
                "ordinary synthetic text",
                encoding="utf-8"
            )

        report = scan_paths(
            [str(self.root)],
            max_files=2
        )

        self.assertEqual(report["files_considered"], 2)
        self.assertEqual(report["files_scanned"], 2)
        self.assertIn("max_files", report["limits_reached"])
        self.assertLessEqual(report["files_considered"], 2)

    def test_03_total_bytes_exact_boundary(self):
        target = self.root / "exact.txt"
        target.write_bytes(b"A" * 10)

        report = scan_paths(
            [str(target)],
            max_total_bytes=10
        )

        self.assertEqual(report["bytes_read"], 10)
        self.assertEqual(report["files_scanned"], 1)
        self.assertLessEqual(report["bytes_read"], 10)

    def test_04_total_bytes_over_limit(self):
        target = self.root / "oversized_total.txt"
        target.write_bytes(b"A" * 11)

        report = scan_paths(
            [str(target)],
            max_total_bytes=10
        )

        self.assertEqual(report["bytes_read"], 0)
        self.assertEqual(report["files_scanned"], 0)
        self.assertIn("max_total_bytes", report["limits_reached"])
        self.assertEqual(
            report["skipped"][0]["reason"],
            "total_bytes_limit"
        )

    def test_05_max_findings_is_enforced(self):
        target = self.root / "findings.txt"
        target.write_text(
            "password=SyntheticPassword123\n"
            "api_key=SyntheticApiKey123456\n"
            "access_token=SyntheticAccessToken123456\n",
            encoding="utf-8"
        )

        report = scan_paths(
            [str(target)],
            max_findings=2
        )

        self.assertEqual(report["finding_count"], 2)
        self.assertEqual(len(report["findings"]), 2)
        self.assertIn("max_findings", report["limits_reached"])

        for finding in report["findings"]:
            self.assertEqual(
                finding["masked_preview"],
                "[REDACTED]"
            )
            self.assertFalse(finding["secret_value_saved"])

    def test_06_scan_text_backward_compatibility(self):
        findings = scan_text(
            "password=SyntheticPassword123"
        )

        self.assertEqual(len(findings), 1)
        self.assertEqual(
            findings[0]["masked_preview"],
            "[REDACTED]"
        )

    def test_07_scan_text_finding_limit(self):
        text = (
            "password=SyntheticPassword123\n"
            "api_key=SyntheticApiKey123456\n"
            "access_token=SyntheticAccessToken123456\n"
        )

        findings = scan_text(
            text,
            "synthetic.txt",
            max_findings=1
        )

        self.assertEqual(len(findings), 1)

    def test_08_scan_paths_backward_compatibility(self):
        target = self.root / "legacy.txt"
        target.write_text(
            "password=SyntheticPassword123",
            encoding="utf-8"
        )

        report = scan_paths([str(target)])

        self.assertEqual(report["files_scanned"], 1)
        self.assertEqual(report["finding_count"], 1)

    def test_09_invalid_limits(self):
        invalid_values = [
            0,
            -1,
            True,
            False,
            1.5,
            "100",
            None,
        ]

        parameters = [
            "max_file_bytes",
            "max_files",
            "max_total_bytes",
            "max_findings",
        ]

        for parameter in parameters:
            for value in invalid_values:
                with self.subTest(parameter=parameter, value=value):
                    with self.assertRaises(ValueError):
                        scan_paths(
                            [],
                            **{parameter: value}
                        )

    def test_10_secret_values_are_not_returned(self):
        secret = "SyntheticSecretNeverExpose987654"
        findings = scan_text(
            "password=" + secret
        )

        self.assertEqual(len(findings), 1)
        self.assertNotIn(
            secret,
            str(findings)
        )
        self.assertEqual(
            findings[0]["masked_preview"],
            "[REDACTED]"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
