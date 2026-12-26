"""NASA 3.0 - Professional Coding Intelligence."""

from .profile_manager import ProfileManager


_manager = ProfileManager()


SYSTEM_PROMPT = _manager.build_system_prompt("CODING")


def get_system_prompt(project_context=None):
    """Backward-compatible coding system prompt API."""
    return _manager.build_system_prompt(
        "CODING",
        context=project_context
    )


def get_profile_info():
    return {
        "name": "NASA Coding Intelligence",
        "version": "1.0",
        "specialization": "Professional Software Development",
        "languages": [
            "Python",
            "PowerShell 5.1",
            "JavaScript"
        ],
        "ready": True
    }