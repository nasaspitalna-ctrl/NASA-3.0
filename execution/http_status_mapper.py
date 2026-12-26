class HTTPStatusMapper:
    VERSION = "1.0"

    STATUS_CODES = {
        "success": 200,
        "rejected": 403,
        "approval_required": 403,
        "analysis_error": 500,
        "error": 502,
        "timeout": 504,
    }

    @classmethod
    def get_status_code(cls, status):
        if not isinstance(status, str):
            return 500

        return cls.STATUS_CODES.get(status, 500)