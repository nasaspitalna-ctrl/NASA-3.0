import tempfile
import unittest

from pathlib import Path
from unittest.mock import patch

from security.credential_exposure.analyzer import scan_paths


class TestQA17SecurityHardening(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    # --------------------------------------
    # 1. TOCTOU
    # --------------------------------------


    def test_01_file_growth_between_stat_and_read(self):
        target = self.root / "changing.txt"
        target.write_text("small", encoding="utf-8")

        original_open = Path.open

        class MutatingReader:
            def __init__(self, handle):
                self.handle = handle
                self.mutated = False

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                self.handle.close()

            def fileno(self):
                return self.handle.fileno()

            def read(self, size=-1):
                if not self.mutated:
                    self.mutated = True
                    with open(target, "wb") as writer:
                        writer.write(b"X" * 256)

                return self.handle.read(size)

        def patched_open(path, *args, **kwargs):
            handle = original_open(path, *args, **kwargs)

            if path == target:
                return MutatingReader(handle)

            return handle

        with patch.object(Path, "open", new=patched_open):
            report = scan_paths(
                [str(target)],
                max_file_bytes=64
            )

        self.assertEqual(
            report["files_scanned"],
            0,
            "TOCTOU: oversized file was scanned after growing"
        )

        self.assertTrue(
            any(
                item["path"] == target.name
                and item["reason"] == "file_too_large"
                for item in report["skipped"]
            ),
            "Expected oversized file to be skipped"
        )

    # --------------------------------------
    # 2. ACCESS DENIED
    # --------------------------------------

    def test_02_permission_error_is_handled(self):
        target = self.root / "restricted.txt"
        target.write_text(
            'password = "NASA_SYNTHETIC_TEST_VALUE"',
            encoding="utf-8"
        )

        original_open = Path.open

        def deny_open(path, *args, **kwargs):
            if path == target:
                raise PermissionError("Synthetic access denied")

            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", new=deny_open):
            report = scan_paths([str(target)])

        self.assertEqual(report["files_scanned"], 0)

        self.assertTrue(
            any(
                item["path"] == target.name
                and item["reason"] == "PermissionError"
                for item in report["skipped"]
            )
        )

    # --------------------------------------
    # 3. SYMBOLIC LINK / DIRECTORY CYCLE
    # --------------------------------------

    def test_03_directory_symlink_cycle(self):
        parent = self.root / "parent"
        child = parent / "child"

        child.mkdir(parents=True)

        target = child / "sample.txt"
        target.write_text("ordinary synthetic text", encoding="utf-8")

        link = child / "back_to_parent"

        try:
            link.symlink_to(parent, target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(
                "Directory symlink unavailable: {}".format(exc)
            )

        report = scan_paths([str(parent)])

        self.assertGreaterEqual(report["files_scanned"], 1)

        self.assertLessEqual(
            report["files_scanned"],
            2,
            "Unexpected repeated traversal through directory symlink"
        )

    def test_04_file_symlink(self):
        target = self.root / "original.txt"
        target.write_text(
            'password = "NASA_SYNTHETIC_LINK_VALUE"',
            encoding="utf-8"
        )

        link = self.root / "linked.txt"

        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(
                "File symlink unavailable: {}".format(exc)
            )

        report = scan_paths([str(link)])

        self.assertGreaterEqual(
            report["files_scanned"],
            0
        )

        self.assertIsInstance(report["findings"], list)

    # --------------------------------------
    # 4. SAME BASENAME COLLISION
    # --------------------------------------

    def test_05_same_filename_in_different_directories(self):
        first_dir = self.root / "first"
        second_dir = self.root / "second"

        first_dir.mkdir()
        second_dir.mkdir()

        first = first_dir / "config.txt"
        second = second_dir / "config.txt"

        first.write_text(
            'password = "NASA_SYNTHETIC_FIRST_VALUE"',
            encoding="utf-8"
        )

        second.write_text(
            'password = "NASA_SYNTHETIC_SECOND_VALUE"',
            encoding="utf-8"
        )

        report = scan_paths([
            str(first),
            str(second)
        ])

        self.assertEqual(report["files_scanned"], 2)

        sources = {
            finding["source"]
            for finding in report["findings"]
        }

        self.assertEqual(
            len(sources),
            2,
            "Filename collision: different files have indistinguishable source values"
        )

    # --------------------------------------
    # 5. LARGE FILE LIMIT
    # --------------------------------------

    def test_06_file_over_size_limit_is_skipped(self):
        target = self.root / "large.txt"
        target.write_bytes(b"A" * 1024)

        report = scan_paths(
            [str(target)],
            max_file_bytes=128
        )

        self.assertEqual(report["files_scanned"], 0)

        self.assertTrue(
            any(
                item["path"] == target.name
                and item["reason"] == "file_too_large"
                for item in report["skipped"]
            )
        )

    def test_07_zero_size_limit_is_rejected(self):
        target = self.root / "normal.txt"
        target.write_text("ordinary text", encoding="utf-8")

        with self.assertRaises(ValueError):
            scan_paths(
                [str(target)],
                max_file_bytes=0
            )

    # --------------------------------------
    # 6. REPEATED AND MIXED INPUT PATHS
    # --------------------------------------

    def test_08_repeated_input_is_deterministic(self):
        target = self.root / "repeat.txt"
        target.write_text(
            'password = "NASA_SYNTHETIC_REPEAT_VALUE"',
            encoding="utf-8"
        )

        paths = [
            str(target),
            str(target)
        ]

        first = scan_paths(paths)
        second = scan_paths(paths)

        self.assertEqual(
            first["files_scanned"],
            second["files_scanned"]
        )

        self.assertEqual(
            first["finding_count"],
            second["finding_count"]
        )

        self.assertEqual(
            first["findings"],
            second["findings"]
        )

    def test_09_mixed_valid_missing_and_unsupported_paths(self):
        valid = self.root / "valid.txt"
        binary = self.root / "data.bin"
        missing = self.root / "missing.txt"

        valid.write_text(
            'password = "NASA_SYNTHETIC_MIXED_VALUE"',
            encoding="utf-8"
        )

        binary.write_bytes(b"\x00\x01\x02\x03")

        report = scan_paths([
            str(valid),
            str(missing),
            str(binary)
        ])

        self.assertEqual(report["files_scanned"], 1)

        self.assertGreaterEqual(report["files_skipped"], 2)

        self.assertIsInstance(report["findings"], list)
        self.assertIsInstance(report["skipped"], list)


if __name__ == "__main__":
    unittest.main(verbosity=2)
