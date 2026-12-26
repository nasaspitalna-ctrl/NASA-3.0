import json
import tempfile
import unittest
from pathlib import Path

from security.credential_exposure.analyzer import scan_paths


class CredentialAnalyzerQA13(unittest.TestCase):

    def test_01_nested_directory_scan(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            nested = root / "level1" / "level2"
            nested.mkdir(parents=True)

            (nested / "config.txt").write_text(
                'password="SyntheticPassword987"',
                encoding="utf-8"
            )

            report = scan_paths([str(root)])

            self.assertEqual(report["files_scanned"], 1)
            self.assertGreater(report["finding_count"], 0)

    def test_02_same_filename_in_different_directories(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dir_a = root / "a"
            dir_b = root / "b"
            dir_a.mkdir()
            dir_b.mkdir()

            (dir_a / "config.txt").write_text(
                'password="SyntheticPassword111"',
                encoding="utf-8"
            )
            (dir_b / "config.txt").write_text(
                'password="SyntheticPassword222"',
                encoding="utf-8"
            )

            report = scan_paths([str(root)])

            self.assertEqual(report["files_scanned"], 2)
            self.assertEqual(report["finding_count"], 2)

            for finding in report["findings"]:
                self.assertEqual(finding["source"], "config.txt")
                self.assertNotIn("SyntheticPassword", json.dumps(finding))

    def test_03_mixed_valid_and_missing_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "valid.txt"
            missing = root / "missing.txt"

            source.write_text("ordinary documentation", encoding="utf-8")

            report = scan_paths([str(source), str(missing)])

            self.assertEqual(report["files_scanned"], 1)
            self.assertEqual(report["files_skipped"], 1)
            self.assertEqual(report["skipped"][0]["reason"], "not_found")

    def test_04_unsupported_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "data.bin"
            source.write_bytes(b"\x00\x01\x02\x03")

            report = scan_paths([str(source)])

            self.assertEqual(report["files_scanned"], 0)
            self.assertEqual(report["files_skipped"], 1)
            self.assertEqual(
                report["skipped"][0]["reason"],
                "unsupported_or_binary"
            )

    def test_05_oversized_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "large.txt"
            source.write_text("A" * 128, encoding="utf-8")

            report = scan_paths([str(source)], max_file_bytes=32)

            self.assertEqual(report["files_scanned"], 0)
            self.assertEqual(report["files_skipped"], 1)
            self.assertEqual(
                report["skipped"][0]["reason"],
                "file_too_large"
            )

    def test_06_repeated_scan_is_deterministic(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "stable.txt"
            source.write_text(
                'password="SyntheticPassword987"',
                encoding="utf-8"
            )

            first = scan_paths([str(source)])
            second = scan_paths([str(source)])

            self.assertEqual(first, second)

    def test_07_updated_file_is_rescanned(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "updated.txt"

            source.write_text(
                "ordinary documentation",
                encoding="utf-8"
            )
            first = scan_paths([str(source)])

            source.write_text(
                'password="SyntheticPassword987"',
                encoding="utf-8"
            )
            second = scan_paths([str(source)])

            self.assertEqual(first["finding_count"], 0)
            self.assertGreater(second["finding_count"], 0)

    def test_08_report_has_consistent_counters(self):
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
            (root / "three.bin").write_bytes(b"\x00\x01")

            report = scan_paths([str(root)])

            self.assertEqual(
                report["files_scanned"] + report["files_skipped"],
                3
            )
            self.assertEqual(
                report["finding_count"],
                len(report["findings"])
            )
            self.assertEqual(
                report["files_skipped"],
                len(report["skipped"])
            )

            restored = json.loads(json.dumps(report))
            self.assertEqual(restored, report)


if __name__ == "__main__":
    unittest.main(verbosity=2)
