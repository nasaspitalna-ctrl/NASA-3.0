import unittest

from execution.http_status_mapper import HTTPStatusMapper


class HTTPStatusMapperTests(unittest.TestCase):

    def test_success(self):
        self.assertEqual(
            HTTPStatusMapper.get_status_code("success"), 200
        )

    def test_rejected(self):
        self.assertEqual(
            HTTPStatusMapper.get_status_code("rejected"), 403
        )

    def test_approval_required(self):
        self.assertEqual(
            HTTPStatusMapper.get_status_code("approval_required"), 403
        )

    def test_analysis_error(self):
        self.assertEqual(
            HTTPStatusMapper.get_status_code("analysis_error"), 500
        )

    def test_execution_error(self):
        self.assertEqual(
            HTTPStatusMapper.get_status_code("error"), 502
        )

    def test_timeout(self):
        self.assertEqual(
            HTTPStatusMapper.get_status_code("timeout"), 504
        )

    def test_unknown_status(self):
        self.assertEqual(
            HTTPStatusMapper.get_status_code("unknown"), 500
        )

    def test_non_string_status(self):
        for value in (None, 123, [], {}):
            with self.subTest(value=value):
                self.assertEqual(
                    HTTPStatusMapper.get_status_code(value), 500
                )


if __name__ == "__main__":
    unittest.main()