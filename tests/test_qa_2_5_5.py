import json
import tempfile
import threading
import traceback
import unittest
from pathlib import Path
from unittest.mock import patch

from security.credential_exposure.cli import _write_report


class TestQA255AtomicWriteConcurrency(unittest.TestCase):

    def test_01_parallel_writes_to_same_file_remain_valid_json(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "shared.json"
            workers = 8
            barrier = threading.Barrier(workers)
            errors = []

            def writer(index):
                try:
                    report = {
                        "worker": index,
                        "payload": [index] * 1000,
                        "status": "complete",
                    }
                    barrier.wait(timeout=10)
                    for _ in range(5):
                        _write_report(output, report)
                except Exception as exc:
                    errors.append(traceback.format_exc())

            threads = [
                threading.Thread(target=writer, args=(i,))
                for i in range(workers)
            ]

            for thread in threads:
                thread.start()

            for thread in threads:
                thread.join(timeout=30)

            self.assertFalse(
                any(thread.is_alive() for thread in threads),
                "A writer thread did not finish."
            )
            self.assertEqual(errors, [])

            restored = json.loads(output.read_text(encoding="utf-8"))
            self.assertIn(restored["worker"], range(workers))
            self.assertEqual(restored["status"], "complete")
            self.assertEqual(
                restored["payload"],
                [restored["worker"]] * 1000
            )

    def test_02_parallel_writes_to_separate_files_are_independent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            workers = 6
            barrier = threading.Barrier(workers)
            errors = []

            def writer(index):
                try:
                    output = root / ("report_%s.json" % index)
                    report = {
                        "worker": index,
                        "value": "report_%s" % index,
                    }
                    barrier.wait(timeout=10)
                    _write_report(output, report)
                except Exception as exc:
                    errors.append(traceback.format_exc())

            threads = [
                threading.Thread(target=writer, args=(i,))
                for i in range(workers)
            ]

            for thread in threads:
                thread.start()

            for thread in threads:
                thread.join(timeout=30)

            self.assertFalse(any(t.is_alive() for t in threads))
            self.assertEqual(errors, [])

            for index in range(workers):
                output = root / ("report_%s.json" % index)
                restored = json.loads(
                    output.read_text(encoding="utf-8")
                )
                self.assertEqual(restored["worker"], index)

    def test_03_concurrent_writes_use_unique_temp_files(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "shared.json"
            workers = 8
            barrier = threading.Barrier(workers)
            errors = []
            names = []
            names_lock = threading.Lock()

            original_named_temporary_file = tempfile.NamedTemporaryFile

            def tracked_named_temporary_file(*args, **kwargs):
                handle = original_named_temporary_file(*args, **kwargs)
                with names_lock:
                    names.append(handle.name)
                return handle

            def writer(index):
                try:
                    barrier.wait(timeout=10)
                    _write_report(
                        output,
                        {"worker": index, "payload": "x" * 100}
                    )
                except Exception as exc:
                    errors.append(traceback.format_exc())

            with patch(
                "security.credential_exposure.cli.tempfile.NamedTemporaryFile",
                side_effect=tracked_named_temporary_file
            ):
                threads = [
                    threading.Thread(target=writer, args=(i,))
                    for i in range(workers)
                ]

                for thread in threads:
                    thread.start()

                for thread in threads:
                    thread.join(timeout=30)

            self.assertFalse(any(t.is_alive() for t in threads))
            self.assertEqual(errors, [])
            self.assertEqual(len(names), workers)
            self.assertEqual(len(set(names)), workers)

    def test_04_repeated_writes_leave_the_last_report(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "report.json"

            for index in range(20):
                _write_report(
                    output,
                    {
                        "sequence": index,
                        "status": "complete",
                    }
                )

                restored = json.loads(
                    output.read_text(encoding="utf-8")
                )
                self.assertEqual(restored["sequence"], index)

            self.assertEqual(restored["status"], "complete")

    def test_05_repeated_serialization_errors_leave_no_temp_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / "report.json"

            previous = {
                "status": "previous",
                "sequence": 1,
            }
            _write_report(output, previous)

            for index in range(10):
                invalid_report = {
                    "status": "invalid",
                    "sequence": index,
                    "unsupported": {1, 2, 3},
                }

                with self.assertRaises(TypeError):
                    _write_report(output, invalid_report)

                restored = json.loads(
                    output.read_text(encoding="utf-8")
                )
                self.assertEqual(restored, previous)

            temporary_files = list(
                root.glob(".credential-report-*.tmp")
            )
            self.assertEqual(temporary_files, [])


if __name__ == "__main__":
    unittest.main()
