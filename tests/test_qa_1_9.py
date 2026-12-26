import json
import os
import tempfile
import unittest

from pathlib import Path

from security.credential_exposure.analyzer import scan_paths


class TestQA19PathHandling(unittest.TestCase):

    def test_01_relative_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "sample.txt"
            target.write_text("ordinary text", encoding="utf-8")

            previous = Path.cwd()
            try:
                os.chdir(root)
                report = scan_paths(["sample.txt"])
            finally:
                os.chdir(previous)

            self.assertEqual(report["files_scanned"], 1)

    def test_02_parent_directory_component(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            parent = root / "parent"
            child = parent / "child"
            child.mkdir(parents=True)

            target = parent / "sample.txt"
            target.write_text("ordinary text", encoding="utf-8")

            report = scan_paths([
                str(child / ".." / "sample.txt")
            ])

            self.assertEqual(report["files_scanned"], 1)

    def test_03_absolute_path(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "sample.txt"
            target.write_text("ordinary text", encoding="utf-8")

            report = scan_paths([str(target)])

            self.assertEqual(report["files_scanned"], 1)

    def test_04_nested_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            nested = root / "a" / "b" / "c"
            nested.mkdir(parents=True)

            (root / "one.txt").write_text("one", encoding="utf-8")
            (nested / "two.txt").write_text("two", encoding="utf-8")

            report = scan_paths([str(root)])

            self.assertEqual(report["files_scanned"], 2)

    def test_05_file_symlink_deduplicated(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "target.txt"
            link = root / "link.txt"

            target.write_text("ordinary text", encoding="utf-8")

            try:
                link.symlink_to(target)
            except (OSError, NotImplementedError):
                self.skipTest("File symlink unavailable")

            report = scan_paths([str(target), str(link)])

            self.assertEqual(report["files_scanned"], 1)

    def test_06_directory_symlink_cycle(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            nested = root / "nested"
            nested.mkdir()

            (nested / "sample.txt").write_text(
                "ordinary text", encoding="utf-8"
            )

            link = nested / "cycle"

            try:
                link.symlink_to(root, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Directory symlink unavailable")

            report = scan_paths([str(root)])

            self.assertEqual(report["files_scanned"], 1)

    def test_07_repeated_path_deduplicated(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "sample.txt"
            target.write_text("ordinary text", encoding="utf-8")

            report = scan_paths([
                str(target),
                str(target),
                str(target)
            ])

            self.assertEqual(report["files_scanned"], 1)

    def test_08_report_does_not_expose_absolute_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "sample.txt"

            target.write_text(
                'password = "NASA_QA19_SYNTHETIC_SECRET"',
                encoding="utf-8"
            )

            report = scan_paths([str(target)])
            serialized = json.dumps(report)

            self.assertNotIn(str(root), serialized)
            self.assertNotIn(
                "NASA_QA19_SYNTHETIC_SECRET",
                serialized
            )

    def test_09_output_inside_input_is_not_scanned(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "source.txt"
            output = root / "report.json"

            source.write_text("ordinary text", encoding="utf-8")

            report = scan_paths([str(root)])

            self.assertFalse(output.exists())
            self.assertEqual(report["files_scanned"], 1)

    def test_10_parent_and_child_inputs_are_deduplicated(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            child = root / "child"
            child.mkdir()

            target = child / "sample.txt"
            target.write_text("ordinary text", encoding="utf-8")

            report = scan_paths([
                str(root),
                str(child),
                str(target)
            ])

            self.assertEqual(report["files_scanned"], 1)


if __name__ == "__main__":
    unittest.main()
