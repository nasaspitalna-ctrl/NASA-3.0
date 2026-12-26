import re


class CommandValidator:
    """Strict allowlist validator for basic read-only PowerShell commands."""

    VERSION = "1.0"

    ALLOWED_COMMANDS = frozenset({
        "Get-Date",
        "Get-Location",
        "Get-Process",
        "Get-Service",
        "Get-Culture",
        "Get-ComputerInfo",
    })

    FORBIDDEN_CHARACTERS = re.compile(
        r"[;&|<>`$()\r\n]"
    )

    def validate(self, command):
        if not isinstance(command, str):
            return self._reject("Command must be a string.")

        command = command.strip()

        if not command:
            return self._reject("Command cannot be empty.")

        if len(command) > 100:
            return self._reject("Command exceeds maximum length.")

        if self.FORBIDDEN_CHARACTERS.search(command):
            return self._reject(
                "Command contains a forbidden operator or character."
            )

        if any(character.isspace() for character in command):
            return self._reject(
                "Arguments and multi-token commands are not allowed."
            )

        if command not in self.ALLOWED_COMMANDS:
            return self._reject(
                "Command is not present in the allowlist."
            )

        return {
            "valid": True,
            "approved": True,
            "command": command,
            "version": self.VERSION,
            "reason": "Exact allowlisted read-only command.",
        }

    def _reject(self, reason):
        return {
            "valid": False,
            "approved": False,
            "command": None,
            "version": self.VERSION,
            "reason": reason,
        }