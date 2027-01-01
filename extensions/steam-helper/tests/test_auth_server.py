import unittest
from unittest.mock import patch, MagicMock
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import steam_auth_server as auth

CALLBACK = "http://127.0.0.1:8767/auth/callback?state=test-state"

def valid_fields(steamid="76561198000000000"):
    identity = "https://steamcommunity.com/openid/id/" + steamid
    return {
        "openid.ns": "http://specs.openid.net/auth/2.0",
        "openid.mode": "id_res",
        "openid.op_endpoint": auth.STEAM_OPENID,
        "openid.claimed_id": identity,
        "openid.identity": identity,
        "openid.return_to": CALLBACK,
        "openid.response_nonce": "2027-01-01T00:00:00Ztest",
        "openid.assoc_handle": "test-handle"
    }

class SteamAuthTests(unittest.TestCase):
    def test_rejects_missing_openid_fields(self):
        with self.assertRaises(ValueError):
            auth.verify_assertion({}, CALLBACK)

    def test_rejects_wrong_endpoint(self):
        fields = valid_fields()
        fields["openid.op_endpoint"] = "https://evil.example/login"
        with self.assertRaises(ValueError):
            auth.verify_assertion(fields, CALLBACK)

    def test_rejects_mismatched_identity(self):
        fields = valid_fields()
        fields["openid.identity"] = "https://steamcommunity.com/openid/id/76561198000000001"
        with self.assertRaises(ValueError):
            auth.verify_assertion(fields, CALLBACK)

    def test_rejects_wrong_callback(self):
        with self.assertRaises(ValueError):
            auth.verify_assertion(valid_fields(), CALLBACK + "-attacker")

    def test_rejects_wrong_mode(self):
        fields = valid_fields()
        fields["openid.mode"] = "checkid_setup"
        with self.assertRaises(ValueError):
            auth.verify_assertion(fields, CALLBACK)

    @patch.object(auth, "urlopen")
    def test_accepts_verified_steam_assertion(self, mocked):
        response = MagicMock()
        response.read.return_value = b"is_valid:true\\n"
        response.__enter__.return_value = response
        mocked.return_value = response
        self.assertEqual(auth.verify_assertion(valid_fields(), CALLBACK), "76561198000000000")

if __name__ == "__main__":
    unittest.main()
