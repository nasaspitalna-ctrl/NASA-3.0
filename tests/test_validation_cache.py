import tempfile
import unittest
from pathlib import Path

from quality.validation_cache import ValidationCache


class ValidationCacheTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        (self.root / "main.py").write_text(
            "def main():\n    return 42\n",
            encoding="utf-8"
        )

        self.files = ["main.py"]

        self.result = {
            "valid": True,
            "issues": [],
            "checked_files": 1,
            "validator_version": "1.0",
        }

        self.cache = ValidationCache()

    def tearDown(self):
        self.temp.cleanup()

    def test_initial_cache_miss(self):
        self.assertIsNone(
            self.cache.get(self.root, self.files)
        )

    def test_store_and_retrieve(self):
        self.assertTrue(
            self.cache.set(self.root, self.files, self.result)
        )

        cached = self.cache.get(self.root, self.files)

        self.assertEqual(cached, self.result)

    def test_content_change_invalidates_old_entry(self):
        self.cache.set(self.root, self.files, self.result)

        (self.root / "main.py").write_text(
            "def main():\n    return 99\n",
            encoding="utf-8"
        )

        self.assertIsNone(
            self.cache.get(self.root, self.files)
        )

    def test_result_is_deep_copied(self):
        self.cache.set(self.root, self.files, self.result)

        cached = self.cache.get(self.root, self.files)
        cached["issues"].append("modified externally")

        second = self.cache.get(self.root, self.files)

        self.assertEqual(second["issues"], [])

    def test_path_traversal_rejected(self):
        self.assertFalse(
            self.cache.set(
                self.root,
                ["../outside.py"],
                self.result
            )
        )

    def test_absolute_path_rejected(self):
        self.assertFalse(
            self.cache.set(
                self.root,
                [str(self.root / "main.py")],
                self.result
            )
        )

    def test_missing_file_not_cached(self):
        self.assertFalse(
            self.cache.set(
                self.root,
                ["missing.py"],
                self.result
            )
        )

    def test_symlink_not_cached(self):
        external = self.root.parent / (
            self.root.name + "_external.py"
        )

        external.write_text("secret = False\n", encoding="utf-8")

        link = self.root / "linked.py"

        try:
            link.symlink_to(external)

            self.assertFalse(
                self.cache.set(
                    self.root,
                    ["linked.py"],
                    self.result
                )
            )

        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation unavailable")

        finally:
            if link.exists() or link.is_symlink():
                link.unlink()

            if external.exists():
                external.unlink()

    def test_invalidate_project(self):
        self.cache.set(self.root, self.files, self.result)

        removed = self.cache.invalidate(self.root)

        self.assertEqual(removed, 1)
        self.assertEqual(self.cache.stats()["entries"], 0)

    def test_statistics(self):
        self.cache.set(self.root, self.files, self.result)
        self.cache.get(self.root, self.files)
        self.cache.get(self.root, self.files)

        stats = self.cache.stats()

        self.assertEqual(stats["stores"], 1)
        self.assertEqual(stats["hits"], 2)

    def test_invalid_result_rejected(self):
        with self.assertRaises(ValueError):
            self.cache.set(
                self.root,
                self.files,
                {"issues": []}
            )

    def test_disabled_cache(self):
        disabled = ValidationCache(enabled=False)

        self.assertFalse(
            disabled.set(self.root, self.files, self.result)
        )

        self.assertIsNone(
            disabled.get(self.root, self.files)
        )


if __name__ == "__main__":
    unittest.main()