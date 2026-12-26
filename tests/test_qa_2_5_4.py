import json
import tempfile
import unittest
from pathlib import Path

from security.credential_exposure.cli import _write_report


class TestQA254ReportSchemaAndSerialization(unittest.TestCase):

    def test_01_incomplete_report_is_serialized_without_schema_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "report.json"
            report = {"analyzer": "test"}

            _write_report(output, report)

            restored = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(restored, report)

    def test_02_wrong_field_types_are_serialized_without_schema_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "report.json"
            report = {
                "files_scanned": "not-an-integer",
                "finding_count": None,
                "version": ["unexpected", "list"],
            }

            _write_report(output, report)

            restored = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(restored, report)

    def test_03_malformed_findings_and_skipped_are_serialized(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "report.json"
            report = {
                "findings": {"unexpected": "object"},
                "skipped": "not-a-list",
            }

            _write_report(output, report)

            restored = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(restored, report)

    def test_04_inconsistent_counters_are_serialized_without_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "report.json"
            report = {
                "files_scanned": 100,
                "files_skipped": 50,
                "finding_count": 999,
                "findings": [],
                "skipped": [],
            }

            _write_report(output, report)

            restored = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(restored, report)

    def test_05_serialization_failure_preserves_previous_report(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "report.json"
            previous = {
                "status": "previous_report",
                "finding_count": 3,
            }

            output.write_text(
                json.dumps(previous),
                encoding="utf-8"
            )

            invalid_report = {
                "status": "new_report",
                "unsupported": {1, 2, 3},
            }

            with self.assertRaises(TypeError):
                _write_report(output, invalid_report)

            restored = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(restored, previous)

            temporary_files = list(
                output.parent.glob(".credential-report-*.tmp")
            )
            self.assertEqual(temporary_files, [])


if __name__ == "__main__":
    unittest.main()
