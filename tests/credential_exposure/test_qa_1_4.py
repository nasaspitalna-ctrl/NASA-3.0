import json
import tempfile
import unittest
from pathlib import Path

from security.credential_exposure.analyzer import scan_paths


class CredentialAnalyzerQA14(unittest.TestCase):

    def test_01_invalid_utf8_is_handled(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "invalid.txt"
            source.write_bytes(
                b'ordinary text \xff\xfe password="SyntheticPassword987"'
            )

            report = scan_paths([str(source)])

            self.assertEqual(report["files_scanned"], 1)
            self.assertGreater(report["finding_count"], 0)

    def test_02_unicode_filename_and_content(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "конфигурация.txt"
            source.write_text(
                'password="SyntheticPassword987"\n'
                'описание=тест',
                encoding="utf-8"
            )

            report = scan_paths([str(source)])

            self.assertEqual(report["files_scanned"], 1)
            self.assertGreater(report["finding_count"], 0)

    def test_03_deep_directory_structure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            nested = root

            for index in range(12):
                nested = nested / ("level" + str(index))
                nested.mkdir()

            source = nested / "deep.txt"
            source.write_text("ordinary documentation", encoding="utf-8")

            report = scan_paths([str(root)])

            self.assertEqual(report["files_scanned"], 1)
            self.assertEqual(report["finding_count"], 0)

    def test_04_empty_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            empty = Path(temp) / "empty"
            empty.mkdir()

            report = scan_paths([str(empty)])

            self.assertEqual(report["files_scanned"], 0)
            self.assertEqual(report["finding_count"], 0)
            self.assertEqual(report["files_skipped"], 0)

    def test_05_no_secret_in_serialized_report(self):
        secret = "SyntheticUniqueSecret_741852963"

        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "secret.txt"
            source.write_text(
                'password="' + secret + '"',
                encoding="utf-8"
            )

            report = scan_paths([str(source)])
            serialized = json.dumps(report, ensure_ascii=False)

            self.assertNotIn(secret, serialized)
            self.assertIn("[REDACTED]", serialized)
            self.assertFalse(report["findings"][0]["secret_value_saved"])

    def test_06_file_symlink_scan(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "target.txt"
            link = root / "linked.txt"

            target.write_text(
                'password="SyntheticPassword987"',
                encoding="utf-8"
            )

            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError) as exc:
                self.skipTest("File symlink unavailable: " + str(exc))

            report = scan_paths([str(link)])

            self.assertEqual(report["files_scanned"], 1)
            self.assertGreater(report["finding_count"], 0)

    def test_07_missing_symlink_is_handled(self):
        with tempfile.TemporaryDirectory() as temp:
            link = Path(temp) / "missing_link.txt"

            report = scan_paths([str(link)])

            self.assertEqual(report["files_scanned"], 0)
            self.assertEqual(report["files_skipped"], 1)
            self.assertEqual(report["skipped"][0]["reason"], "not_found")

    def test_08_mixed_directory_report_is_repeatable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            (root / "one.txt").write_text(
                'password="SyntheticPassword111"',
                encoding="utf-8"
            )
            (root / "two.txt").write_text(
                "ordinary documentation",
                encoding="utf-8"
            )
            (root / "three.bin").write_bytes(b"\x00\x01\x02")

            first = scan_paths([str(root)])
            second = scan_paths([str(root)])

            self.assertEqual(first, second)
            self.assertEqual(first["files_scanned"], 2)
            self.assertEqual(first["files_skipped"], 1)
            self.assertEqual(
                first["finding_count"],
                len(first["findings"])
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
