import tempfile
import unittest
from pathlib import Path

from quality.project_validator import ProjectValidator
from quality.validation_cache import ValidationCache


class ProjectValidatorCacheTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "main.py").write_text(
            "def main():\n    return 42\n",
            encoding="utf-8"
        )
        self.cache = ValidationCache()
        self.validator = ProjectValidator(cache=self.cache)

    def tearDown(self):
        self.temp.cleanup()

    def test_first_validation_stores_result(self):
        result = self.validator.validate(self.root, ["main.py"])

        self.assertTrue(result["valid"])
        self.assertEqual(self.cache.stats()["stores"], 1)

    def test_second_validation_uses_cache(self):
        first = self.validator.validate(self.root, ["main.py"])
        second = self.validator.validate(self.root, ["main.py"])

        self.assertEqual(first, second)
        self.assertEqual(self.cache.stats()["hits"], 1)

    def test_modified_file_is_revalidated(self):
        self.validator.validate(self.root, ["main.py"])

        (self.root / "main.py").write_text(
            "def main(:\n    return 42\n",
            encoding="utf-8"
        )

        result = self.validator.validate(self.root, ["main.py"])

        self.assertFalse(result["valid"])
        self.assertEqual(self.cache.stats()["hits"], 0)

    def test_dictionary_planned_files_supported(self):
        result = self.validator.validate(
            self.root,
            [{"path": "main.py"}]
        )

        self.assertTrue(result["valid"])

    def test_validator_version_is_part_of_cache_key(self):
        self.validator.validate(self.root, ["main.py"])

        original = ProjectValidator.VERSION

        try:
            ProjectValidator.VERSION = "test-version"
            self.validator.validate(self.root, ["main.py"])
            self.assertEqual(self.cache.stats()["hits"], 0)
        finally:
            ProjectValidator.VERSION = original

    def test_unsafe_path_is_not_cached(self):
        result = self.validator.validate(
            self.root,
            ["../outside.py"]
        )

        self.assertFalse(result["valid"])
        self.assertEqual(self.cache.stats()["entries"], 0)

    def test_cache_failure_does_not_break_validation(self):
        class BrokenCache:
            def fingerprint(self, *args, **kwargs):
                raise RuntimeError("Cache unavailable")

        validator = ProjectValidator(cache=BrokenCache())
        result = validator.validate(self.root, ["main.py"])

        self.assertTrue(result["valid"])

    def test_cache_can_be_disabled(self):
        validator = ProjectValidator(
            cache=ValidationCache(enabled=False)
        )

        result = validator.validate(self.root, ["main.py"])

        self.assertTrue(result["valid"])


if __name__ == "__main__":
    unittest.main()