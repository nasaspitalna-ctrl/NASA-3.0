import unittest
from unittest.mock import patch, MagicMock
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import steam_auth_server as auth

class SteamAuthTests(unittest.TestCase):
    def test_rejects_missing_openid_fields(self):
        with self.assertRaises(ValueError):
            auth.verify_assertion({})

    def test_rejects_wrong_endpoint(self):
        fields = {k: "x" for k in ("openid.ns", "openid.mode", "openid.op_endpoint", "openid.claimed_id",
                    "openid.identity", "openid.return_to", "openid.response_nonce", "openid.assoc_handle")}
        fields["openid.op_endpoint"] = "https://evil.example/login"
        with self.assertRaises(ValueError):
            auth.verify_assertion(fields)

    def test_rejects_mismatched_identity(self):
        fields = {k: "x" for k in ("openid.ns", "openid.mode", "openid.op_endpoint", "openid.claimed_id",
                    "openid.identity", "openid.return_to", "openid.response_nonce", "openid.assoc_handle")}
        fields["openid.op_endpoint"] = auth.STEAM_OPENID
        fields["openid.claimed_id"] = "https://steamcommunity.com/openid/id/76561198000000000"
        fields["openid.identity"] = "https://steamcommunity.com/openid/id/76561198000000001"
        with self.assertRaises(ValueError):
            auth.verify_assertion(fields)

    @patch.object(auth, "urlopen")
    def test_accepts_verified_steam_assertion(self, mocked):
        steamid = "76561198000000000"
        fields = {k: "valid" for k in ("openid.ns", "openid.mode", "openid.return_to", "openid.response_nonce", "openid.assoc_handle")}
        fields.update({
            "openid.op_endpoint": auth.STEAM_OPENID,
            "openid.claimed_id": "https://steamcommunity.com/openid/id/" + steamid,
            "openid.identity": "https://steamcommunity.com/openid/id/" + steamid
        })
        response = MagicMock()
        response.read.return_value = b"is_valid:true\n"
        response.__enter__.return_value = response
        mocked.return_value = response
        self.assertEqual(auth.verify_assertion(fields), steamid)

if __name__ == "__main__":
    unittest.main()
