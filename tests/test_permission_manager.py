import unittest

from execution.permission_manager import PermissionManager


class PermissionManagerTests(unittest.TestCase):

    def setUp(self):
        self.manager = PermissionManager()

    def test_default_read_only_mode(self):
        self.assertEqual(self.manager.mode, "READ_ONLY")

    def test_allowed_command(self):
        result = self.manager.check("Get-Date")
        self.assertTrue(result["allowed"])

    def test_unknown_command_denied(self):
        result = self.manager.check("Remove-Item")
        self.assertFalse(result["allowed"])

    def test_approval_required_mode(self):
        self.manager.set_mode("APPROVAL_REQUIRED")
        result = self.manager.check("Get-Date")
        self.assertFalse(result["allowed"])

    def test_explicit_approval(self):
        self.manager.set_mode("APPROVAL_REQUIRED")
        result = self.manager.check("Get-Date", approved=True)
        self.assertTrue(result["allowed"])

    def test_approval_must_be_boolean_true(self):
        self.manager.set_mode("APPROVAL_REQUIRED")
        result = self.manager.check("Get-Date", approved=1)
        self.assertFalse(result["allowed"])

    def test_custom_allowlist(self):
        manager = PermissionManager(
            allowed_commands={"Get-Date"}
        )
        self.assertTrue(manager.check("Get-Date")["allowed"])
        self.assertFalse(manager.check("Get-Process")["allowed"])

    def test_invalid_mode(self):
        with self.assertRaises(ValueError):
            PermissionManager(mode="UNRESTRICTED")

    def test_invalid_mode_update(self):
        with self.assertRaises(ValueError):
            self.manager.set_mode("ADMIN")

    def test_invalid_command(self):
        self.assertFalse(self.manager.check("")["allowed"])
        self.assertFalse(self.manager.check(None)["allowed"])

    def test_status(self):
        status = self.manager.get_status()
        self.assertEqual(status["version"], "1.0")
        self.assertFalse(status["admin_access"])
        self.assertIn("Get-Date", status["allowed_commands"])

    def test_invalid_allowlist(self):
        with self.assertRaises(ValueError):
            PermissionManager(allowed_commands={"Get-Date", 123})


if __name__ == "__main__":
    unittest.main()