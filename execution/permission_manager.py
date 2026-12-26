class PermissionManager:
    """Controls which validated PowerShell commands may execute."""

    VERSION = "1.0"

    READ_ONLY = "READ_ONLY"
    APPROVAL_REQUIRED = "APPROVAL_REQUIRED"

    DEFAULT_ALLOWED = frozenset({
        "Get-Date",
        "Get-Location",
        "Get-Process",
        "Get-Service",
        "Get-Culture",
        "Get-ComputerInfo",
    })

    def __init__(self, allowed_commands=None, mode=READ_ONLY):
        if mode not in (self.READ_ONLY, self.APPROVAL_REQUIRED):
            raise ValueError("Invalid permission mode.")

        commands = (
            self.DEFAULT_ALLOWED
            if allowed_commands is None
            else allowed_commands
        )

        if not isinstance(commands, (set, frozenset, list, tuple)):
            raise ValueError("allowed_commands must be a collection.")

        if any(
            not isinstance(item, str) or not item.strip()
            for item in commands
        ):
            raise ValueError("Every command must be a non-empty string.")

        self.allowed_commands = frozenset(commands)
        self.mode = mode

    def check(self, command, approved=False):
        if not isinstance(command, str) or not command.strip():
            return self._result(False, "Invalid command.")

        if command not in self.allowed_commands:
            return self._result(
                False,
                "Command is not permitted."
            )

        if self.mode == self.APPROVAL_REQUIRED and approved is not True:
            return self._result(
                False,
                "Explicit approval is required."
            )

        return self._result(
            True,
            "Permission granted."
        )

    def set_mode(self, mode):
        if mode not in (self.READ_ONLY, self.APPROVAL_REQUIRED):
            raise ValueError("Invalid permission mode.")

        self.mode = mode
        return self.mode

    def get_status(self):
        return {
            "version": self.VERSION,
            "mode": self.mode,
            "allowed_commands": sorted(self.allowed_commands),
            "admin_access": False,
        }

    def _result(self, allowed, reason):
        return {
            "allowed": allowed,
            "mode": self.mode,
            "reason": reason,
            "version": self.VERSION,
        }