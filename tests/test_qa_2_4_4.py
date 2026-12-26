import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from security.credential_exposure import analyzer


class MutatingReader:
    def __init__(self, handle, mutation):
        self.handle = handle
        self.mutation = mutation

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.handle.close()
        return False

    def fileno(self):
        return self.handle.fileno()

    def read(self, size=-1):
        data = self.handle.read(size)
        self.mutation()
        return data


class ShortReader:
    def __init__(self, handle):
        self.handle = handle

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.handle.close()
        return False

    def fileno(self):
        return self.handle.fileno()

    def read(self, size=-1):
        return self.handle.read(min(size, 5))


class TestQA244ReadMutation(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def create_file(self, name, content):
        path = self.root / name
        path.write_bytes(content)
        return path

    def test_01_file_growth_during_read_is_rejected(self):
        path = self.create_file(
            "growth.txt",
            b"Ordinary synthetic content."
        )
        original_open = Path.open
        original_size = path.stat().st_size

        def simulated_open(target, *args, **kwargs):
            mode = args[0] if args else kwargs.get("mode", "r")
            handle = original_open(target, *args, **kwargs)

            if target == path and mode == "rb":
                def grow_file():
                    with original_open(path, "ab") as writer:
                        writer.write(b"X" * 100)

                return MutatingReader(handle, grow_file)

            return handle

        with patch.object(Path, "open", new=simulated_open):
            report = analyzer.scan_paths(
                [str(path)],
                max_file_bytes=64,
                max_total_bytes=1024
            )

        self.assertEqual(report["files_scanned"], 0)
        self.assertEqual(report["bytes_read"], original_size)
        self.assertTrue(any(
            item["reason"] == "file_too_large"
            for item in report["skipped"]
        ))

    def test_02_file_truncation_during_read_is_detected(self):
        path = self.create_file(
            "truncation.txt",
            b"A" * 40
        )
        original_open = Path.open

        def simulated_open(target, *args, **kwargs):
            mode = args[0] if args else kwargs.get("mode", "r")
            handle = original_open(target, *args, **kwargs)

            if target == path and mode == "rb":
                def truncate_file():
                    path.write_bytes(b"A" * 5)

                return MutatingReader(handle, truncate_file)

            return handle

        with patch.object(Path, "open", new=simulated_open):
            report = analyzer.scan_paths([str(path)])

        self.assertEqual(report["files_scanned"], 0)
        self.assertTrue(any(
            item["reason"] == "file_changed_during_read"
            for item in report["skipped"]
        ))

    def test_03_regular_file_replacement_before_open_is_rejected(self):
        path = self.create_file(
            "replace.txt",
            b"Original synthetic content."
        )
        replacement = self.root / "replacement.tmp"
        replacement.write_bytes(b"Replacement synthetic content.")

        original_open = Path.open
        replaced = {"done": False}

        def simulated_open(target, *args, **kwargs):
            mode = args[0] if args else kwargs.get("mode", "r")

            if (
                target == path
                and mode == "rb"
                and not replaced["done"]
            ):
                replaced["done"] = True
                replacement.replace(path)

            return original_open(target, *args, **kwargs)

        with patch.object(Path, "open", new=simulated_open):
            report = analyzer.scan_paths([str(path)])

        self.assertEqual(report["files_scanned"], 0)
        self.assertTrue(any(
            item["reason"] == "file_changed_before_open"
            for item in report["skipped"]
        ))

    def test_04_short_read_is_not_accepted_as_complete(self):
        path = self.create_file(
            "short_read.txt",
            b"A" * 40
        )
        original_open = Path.open

        def simulated_open(target, *args, **kwargs):
            mode = args[0] if args else kwargs.get("mode", "r")
            handle = original_open(target, *args, **kwargs)

            if target == path and mode == "rb":
                return ShortReader(handle)

            return handle

        with patch.object(Path, "open", new=simulated_open):
            report = analyzer.scan_paths([str(path)])

        self.assertEqual(report["files_scanned"], 0)
        self.assertTrue(any(
            item["reason"] == "incomplete_read"
            for item in report["skipped"]
        ))


if __name__ == "__main__":
    unittest.main(verbosity=2)
