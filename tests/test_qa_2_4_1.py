import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from security.credential_exposure.analyzer import scan_paths


class TestQA241ReadReliability(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def create_file(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_01_malformed_utf8_is_handled(self):
        path = self.create_file(
            "malformed_utf8.txt",
            b"Ordinary synthetic text \xff\xfe\x80 end."
        )

        report = scan_paths([str(path)])

        self.assertEqual(report["files_scanned"], 1)
        self.assertEqual(report["files_skipped"], 0)
        self.assertIsInstance(report["findings"], list)

    def test_02_missing_file_is_skipped(self):
        missing = self.root / "missing.txt"

        report = scan_paths([str(missing)])

        self.assertEqual(report["files_scanned"], 0)
        self.assertEqual(report["files_skipped"], 1)
        self.assertIsInstance(report["skipped"], list)
        self.assertEqual(report["skipped"][0]["reason"], "not_found")

    def test_03_permission_error_is_skipped(self):
        blocked = self.create_file(
            "blocked.txt",
            b"Synthetic read error fixture."
        )

        original_open = Path.open

        def failing_open(path, *args, **kwargs):
            if path.resolve() == blocked.resolve():
                raise PermissionError("Synthetic permission failure")

            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", new=failing_open):
            report = scan_paths([str(blocked)])

        self.assertEqual(report["files_scanned"], 0)
        self.assertEqual(report["files_skipped"], 1)
        self.assertIsInstance(report["skipped"], list)

    def test_04_scanning_continues_after_read_error(self):
        blocked = self.create_file(
            "a_blocked.txt",
            b"Synthetic blocked file."
        )

        valid = self.create_file(
            "b_valid.txt",
            b"Ordinary synthetic valid file."
        )

        original_open = Path.open

        def failing_open(path, *args, **kwargs):
            if path.resolve() == blocked.resolve():
                raise PermissionError("Synthetic permission failure")

            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", new=failing_open):
            report = scan_paths([
                str(blocked),
                str(valid)
            ])

        self.assertEqual(report["files_scanned"], 1)
        self.assertEqual(report["files_skipped"], 1)
        self.assertIsInstance(report["findings"], list)
        self.assertIsInstance(report["skipped"], list)


if __name__ == "__main__":
    unittest.main()