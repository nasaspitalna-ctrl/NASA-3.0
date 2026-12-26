import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from security.credential_exposure import analyzer


class TestQA242PathSafety(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.inside = self.root / "inside"
        self.outside = self.root / "outside"

        self.inside.mkdir()
        self.outside.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def create_file(self, path, content=b"Ordinary synthetic text."):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def create_symlink(self, link, target, target_is_directory=False):
        try:
            os.symlink(
                str(target),
                str(link),
                target_is_directory=target_is_directory
            )
        except (OSError, NotImplementedError) as exc:
            self.skipTest(
                "Symbolic links unavailable in this environment: {}".format(exc)
            )

    def test_01_external_file_symlink_is_not_scanned(self):
        external = self.create_file(
            self.outside / "external.txt"
        )

        link = self.inside / "external_link.txt"
        self.create_symlink(link, external)

        report = analyzer.scan_paths([str(self.inside)])

        self.assertEqual(
            report["files_scanned"],
            0,
            "A file outside the scan root must not be scanned through a symlink."
        )

    def test_02_directory_symlink_is_not_traversed(self):
        external = self.create_file(
            self.outside / "hidden.txt"
        )

        link_dir = self.inside / "external_directory"
        self.create_symlink(
            link_dir,
            self.outside,
            target_is_directory=True
        )

        report = analyzer.scan_paths([str(self.inside)])

        self.assertEqual(
            report["files_scanned"],
            0,
            "A directory symlink must not cause traversal outside the scan root."
        )

    def test_03_duplicate_file_paths_are_scanned_once(self):
        file_path = self.create_file(
            self.inside / "duplicate.txt"
        )

        alternate_path = (
            self.inside / "subdirectory" / ".." / "duplicate.txt"
        )

        report = analyzer.scan_paths([
            str(file_path),
            str(alternate_path),
            str(file_path)
        ])

        self.assertEqual(report["files_scanned"], 1)
        self.assertEqual(report["files_considered"], 1)

    def test_04_directory_and_direct_file_are_deduplicated(self):
        file_path = self.create_file(
            self.inside / "same_file.txt"
        )

        report = analyzer.scan_paths([
            str(self.inside),
            str(file_path)
        ])

        self.assertEqual(report["files_scanned"], 1)
        self.assertEqual(report["files_considered"], 1)

    def test_05_unsupported_file_is_skipped(self):
        self.create_file(
            self.inside / "synthetic.bin",
            b"\x00\x01\x02\x03"
        )

        report = analyzer.scan_paths([str(self.inside)])

        self.assertEqual(report["files_scanned"], 0)
        self.assertEqual(report["files_skipped"], 1)
        self.assertEqual(
            report["skipped"][0]["reason"],
            "unsupported_or_binary"
        )

    def test_06_walk_error_does_not_stop_remaining_scan(self):
        valid = self.create_file(
            self.inside / "valid.txt"
        )

        original_walk = analyzer.os.walk

        def walk_with_synthetic_error(
            top,
            topdown=True,
            onerror=None,
            followlinks=False
        ):
            if onerror is not None:
                onerror(
                    PermissionError(
                        13,
                        "Synthetic directory access failure",
                        str(self.inside / "blocked_directory")
                    )
                )

            yield from original_walk(
                top,
                topdown=topdown,
                onerror=onerror,
                followlinks=followlinks
            )

        with patch.object(
            analyzer.os,
            "walk",
            new=walk_with_synthetic_error
        ):
            report = analyzer.scan_paths([str(self.inside)])

        self.assertEqual(report["files_scanned"], 1)
        self.assertTrue(
            any(
                item["reason"] == "PermissionError"
                for item in report["skipped"]
            )
        )


if __name__ == "__main__":
    unittest.main()