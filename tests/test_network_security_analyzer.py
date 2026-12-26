import json
import tempfile
import unittest
from pathlib import Path

from android.network_security_analyzer import analyze_file, run_analysis


class NetworkSecurityAnalyzerTests(unittest.TestCase):

    def analyze_text(self, text):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "sample.log"
            source.write_text(text, encoding="utf-8")
            return analyze_file(source)

    def test_detect_http_url(self):
        result = self.analyze_text(
            "Request URL: http://example.test/api\n"
        )
        self.assertIn("HTTP_PLAINTEXT_URL", result["finding_counts"])

    def test_detect_tls_error(self):
        result = self.analyze_text(
            "SSLHandshakeException: certificate verify failed\n"
        )
        self.assertIn("TLS_CERTIFICATE_ERROR", result["finding_counts"])

    def test_detect_sensitive_url_parameter(self):
        result = self.analyze_text(
            "GET https://example.test/api?access_token=TEST_SECRET_123\n"
        )
        self.assertIn(
            "SENSITIVE_URL_PARAMETER",
            result["finding_counts"]
        )

    def test_detect_cookie_and_authorization_headers(self):
        result = self.analyze_text(
            "Cookie: session=TEST_COOKIE_VALUE\n"
            "Authorization: Bearer TEST_AUTH_VALUE\n"
        )
        self.assertIn("COOKIE_HEADER", result["finding_counts"])
        self.assertIn("AUTHORIZATION_HEADER", result["finding_counts"])

    def test_detect_redirect(self):
        result = self.analyze_text(
            "HTTP/1.1 302 Found\n"
        )
        self.assertIn("HTTP_REDIRECT", result["finding_counts"])

    def test_secret_values_not_stored_in_report(self):
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "sample.log"
            output = Path(temp) / "report.json"

            source.write_text(
                "Cookie: session=PRIVATE_COOKIE_123\n"
                "Authorization: Bearer PRIVATE_TOKEN_456\n"
                "GET https://example.test/?access_token=PRIVATE_URL_TOKEN\n",
                encoding="utf-8"
            )

            report, report_path = run_analysis(source, output)
            serialized = report_path.read_text(encoding="utf-8")

            self.assertNotIn("PRIVATE_COOKIE_123", serialized)
            self.assertNotIn("PRIVATE_TOKEN_456", serialized)
            self.assertNotIn("PRIVATE_URL_TOKEN", serialized)
            self.assertGreater(report["total_findings"], 0)

    def test_line_count(self):
        result = self.analyze_text("one\ntwo\nthree\n")
        self.assertEqual(result["total_lines"], 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)