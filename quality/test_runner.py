import fnmatch
import subprocess
import sys
import time
from pathlib import Path


class TestRunner:
    """Runs planned unittest files only after explicit user approval."""

    VERSION = "1.0"
    DEFAULT_TIMEOUT = 120
    MAX_TIMEOUT = 600

    def __init__(self, timeout=DEFAULT_TIMEOUT):
        if isinstance(timeout, bool) or not isinstance(timeout, int):
            raise ValueError("timeout must be an integer.")
        if not 1 <= timeout <= self.MAX_TIMEOUT:
            raise ValueError("timeout must be between 1 and 600 seconds.")
        self.timeout = timeout

    def run(self, project_dir, planned_files, approved=False):
        root = Path(project_dir).resolve()
        if not root.is_dir():
            return self._result("failed", "Project directory does not exist.")

        tests = []
        for item in planned_files:
            value = item.get("path") if isinstance(item, dict) else item
            if isinstance(value, str):
                normalized = value.replace("\\", "/")
                name = normalized.rsplit("/", 1)[-1]
                if name.startswith("test_") and name.endswith(".py"):
                    tests.append(normalized)

        if not tests:
            return self._result(
                "skipped",
                "No planned unittest files were found.",
                test_files=[]
            )

        if not approved:
            return self._result(
                "approval_required",
                "Tests were found, but execution requires explicit approval.",
                test_files=tests
            )

        for relative in tests:
            target = root.joinpath(*relative.split("/"))
            try:
                resolved = target.resolve()
                resolved.relative_to(root)
            except (OSError, ValueError):
                return self._result(
                    "failed", "Unsafe test path: " + relative, test_files=tests
                )
            if target.is_symlink() or not resolved.is_file():
                return self._result(
                    "failed", "Missing or unsafe test file: " + relative,
                    test_files=tests
                )

        command = [
            sys.executable, "-I", "-m", "unittest", "discover",
            "-s", str(root), "-p", "test_*.py", "-v"
        ]
        started = time.monotonic()
        try:
            completed = subprocess.run(
                command,
                cwd=str(root),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                shell=False,
                env={
                    "PATH": str(Path(sys.executable).parent),
                    "SYSTEMROOT": __import__("os").environ.get("SYSTEMROOT", ""),
                    "WINDIR": __import__("os").environ.get("WINDIR", ""),
                    "TEMP": __import__("tempfile").gettempdir(),
                    "TMP": __import__("tempfile").gettempdir()
                }
            )
            output = completed.stdout[-20000:]
            status = "passed" if completed.returncode == 0 else "failed"
            return self._result(
                status,
                "Unit tests completed with exit code {}.".format(completed.returncode),
                test_files=tests,
                return_code=completed.returncode,
                elapsed_seconds=round(time.monotonic() - started, 3),
                output=output,
                execution_mode="local_subprocess_not_a_security_sandbox"
            )
        except subprocess.TimeoutExpired as exc:
            output = exc.stdout or ""
            if isinstance(output, bytes):
                output = output.decode("utf-8", errors="replace")
            return self._result(
                "failed", "Unit tests exceeded the time limit.",
                test_files=tests,
                elapsed_seconds=round(time.monotonic() - started, 3),
                output=str(output)[-20000:],
                execution_mode="local_subprocess_not_a_security_sandbox"
            )
        except OSError as exc:
            return self._result(
                "failed", "Could not start test process: " + str(exc),
                test_files=tests
            )

    def _result(self, status, message, **extra):
        result = {
            "status": status,
            "success": status in ("passed", "skipped"),
            "message": message,
            "runner_version": self.VERSION
        }
        result.update(extra)
        return result
