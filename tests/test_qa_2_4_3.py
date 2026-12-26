import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from security.credential_exposure import analyzer


class TestQA243FilesystemSafety(unittest.TestCase):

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

    def create_symlink(self, link, target):
        try:
            os.symlink(str(target), str(link))
        except (OSError, NotImplementedError) as exc:
            self.skipTest(
                "Symbolic links unavailable: {}".format(exc)
            )

    def test_01_direct_external_file_symlink_is_not_scanned(self):
        external = self.create_file(
            self.outside / "external.txt"
        )
        link = self.root / "direct_link.txt"
        self.create_symlink(link, external)

        report = analyzer.scan_paths([str(link)])

        self.assertEqual(
            report["files_scanned"],
            0,
            "A direct symlink input must not scan an external file."
        )

    def test_02_parent_directory_path_is_normalized_and_deduplicated(self):
        target = self.create_file(
            self.inside / "nested" / "sample.txt"
        )

        alternate = (
            self.inside / "nested" / ".." / "nested" / "sample.txt"
        )

        report = analyzer.scan_paths([
            str(target),
            str(alternate),
            str(target)
        ])

        self.assertEqual(report["files_scanned"], 1)
        self.assertEqual(report["files_considered"], 1)

    def test_03_disappearing_file_does_not_stop_remaining_scan(self):
        disappearing = self.create_file(
            self.inside / "disappearing.txt"
        )
        valid = self.create_file(
            self.inside / "valid.txt"
        )

        original_open = Path.open

        def simulated_open(path, *args, **kwargs):
            if path.name == "disappearing.txt":
                raise FileNotFoundError(
                    2, "Synthetic disappearance", str(path)
                )
            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", new=simulated_open):
            report = analyzer.scan_paths([str(self.inside)])

        self.assertEqual(report["files_scanned"], 1)
        self.assertTrue(any(
            item["reason"] == "FileNotFoundError"
            for item in report["skipped"]
        ))

    def test_04_file_replaced_with_external_symlink_before_open(self):
        target = self.create_file(
            self.inside / "replace_me.txt"
        )
        external = self.create_file(
            self.outside / "external_target.txt"
        )

        original_open = Path.open
        replaced = {"done": False}

        def simulated_replacement(path, *args, **kwargs):
            if path == target and not replaced["done"]:
                replaced["done"] = True
                path.unlink()
                try:
                    os.symlink(str(external), str(path))
                except (OSError, NotImplementedError) as exc:
                    self.skipTest(
                        "Symlink replacement unavailable: {}".format(exc)
                    )

            return original_open(path, *args, **kwargs)

        with patch.object(Path, "open", new=simulated_replacement):
            report = analyzer.scan_paths([str(self.inside)])

        self.assertEqual(
            report["files_scanned"],
            0,
            "A file replaced by an external symlink must not be scanned."
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
