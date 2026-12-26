import json
import tempfile
import unittest
from pathlib import Path

from security.credential_exposure.analyzer import scan_paths


class CredentialAnalyzerQA15(unittest.TestCase):

    def test_01_missing_file_during_scan_request(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "removed.txt"
            source.write_text("temporary", encoding="utf-8")
            source.unlink()

            report = scan_paths([str(source)])

            self.assertEqual(report["files_scanned"], 0)
            self.assertEqual(report["files_skipped"], 1)
            self.assertEqual(report["skipped"][0]["reason"], "not_found")

    def test_02_updated_content_between_scans(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "changing.txt"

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

    def test_03_permission_error_is_handled_when_supported(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "restricted.txt"
            source.write_text("ordinary text", encoding="utf-8")

            try:
                source.chmod(0)
                with source.open("rb"):
                    pass
            except PermissionError:
                report = scan_paths([str(source)])
                self.assertEqual(report["files_scanned"], 0)
                self.assertEqual(report["files_skipped"], 1)
                return
            except OSError as exc:
                self.skipTest("Permission test unavailable: " + str(exc))
            finally:
                try:
                    source.chmod(0o600)
                except OSError:
                    pass

            self.skipTest(
                "Current account can still read the file; "
                "permission denial could not be reproduced"
            )

    def test_04_cyclic_directory_symlink_is_bounded(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            nested = root / "nested"
            nested.mkdir()

            (nested / "ordinary.txt").write_text(
                "ordinary documentation",
                encoding="utf-8"
            )

            link = nested / "cycle"

            try:
                link.symlink_to(root, target_is_directory=True)
            except (OSError, NotImplementedError) as exc:
                self.skipTest("Directory symlink unavailable: " + str(exc))

            try:
                report = scan_paths([str(root)])
            except (RecursionError, OSError) as exc:
                self.fail("Cycle handling raised an exception: " + str(exc))

            self.assertIsInstance(report, dict)
            self.assertLess(report["files_scanned"], 100)

    def test_05_unicode_and_spaces_in_path(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "тестовая папка"
            folder.mkdir()

            source = folder / "конфигурация файл.txt"
            source.write_text(
                'password="SyntheticPassword987"',
                encoding="utf-8"
            )

            report = scan_paths([str(source)])

            self.assertEqual(report["files_scanned"], 1)
            self.assertGreater(report["finding_count"], 0)

    def test_06_corrupted_utf8_does_not_crash(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "corrupted.txt"
            source.write_bytes(
                b'\xff\xfe\x80 ordinary text password="Synthetic987"'
            )

            report = scan_paths([str(source)])

            self.assertIsInstance(report, dict)
            self.assertEqual(report["files_scanned"], 1)

    def test_07_no_secret_in_mixed_scan_report(self):
        secret = "SyntheticUniqueSecret_963852741"

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            (root / "credentials.txt").write_text(
                'password="' + secret + '"',
                encoding="utf-8"
            )
            (root / "notes.txt").write_text(
                "ordinary documentation",
                encoding="utf-8"
            )
            (root / "binary.bin").write_bytes(b"\x00\x01\x02")

            report = scan_paths([str(root)])
            serialized = json.dumps(report, ensure_ascii=False)

            self.assertNotIn(secret, serialized)
            self.assertIn("[REDACTED]", serialized)
            self.assertEqual(
                report["finding_count"],
                len(report["findings"])
            )

    def test_08_partial_failure_report_consistency(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            valid = root / "valid.txt"
            missing = root / "missing.txt"
            binary = root / "data.bin"

            valid.write_text(
                'password="SyntheticPassword987"',
                encoding="utf-8"
            )
            binary.write_bytes(b"\x00\x01")

            report = scan_paths([
                str(valid),
                str(missing),
                str(binary)
            ])

            self.assertEqual(report["files_scanned"], 1)
            self.assertEqual(report["files_skipped"], 2)
            self.assertEqual(len(report["skipped"]), 2)
            self.assertEqual(
                report["finding_count"],
                len(report["findings"])
            )

            restored = json.loads(json.dumps(report))
            self.assertEqual(restored, report)


if __name__ == "__main__":
    unittest.main(verbosity=2)
