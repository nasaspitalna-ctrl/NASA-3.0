import unittest
from security.credential_exposure.analyzer import scan_text

class AnalyzerTests(unittest.TestCase):
    def test_password_detected_without_value_disclosure(self):
        findings = scan_text('{"password":"CorrectHorseBattery9"}', "fixture.json")
        self.assertTrue(any(x["type"] == "PASSWORD_FIELD" for x in findings))
        self.assertTrue(all("CorrectHorseBattery9" not in str(x) for x in findings))
        self.assertTrue(all(x["secret_value_saved"] is False for x in findings))

    def test_token_detected(self):
        findings = scan_text('access_token=abcdefghijklmno')
        self.assertTrue(any(x["type"] == "ACCESS_TOKEN_FIELD" for x in findings))

    def test_placeholder_ignored(self):
        findings = scan_text('{"api_key":"your_token"}')
        self.assertEqual(findings, [])

if __name__ == "__main__":
    unittest.main()
