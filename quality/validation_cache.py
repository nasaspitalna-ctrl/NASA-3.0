import copy
import hashlib
import threading
from pathlib import Path


class ValidationCache:
    """Conservative in-memory cache for project validation results."""

    VERSION = "1.1"

    def __init__(self, enabled=True):
        if not isinstance(enabled, bool):
            raise ValueError("enabled must be bool")

        self.enabled = enabled
        self._cache = {}
        self._lock = threading.RLock()
        self._stats = {
            "hits": 0,
            "misses": 0,
            "uncacheable": 0,
            "stores": 0,
            "invalidations": 0,
        }

    def fingerprint(self, project_dir, planned_files):
        if not self.enabled:
            return None

        try:
            root_input = Path(project_dir)

            if root_input.is_symlink():
                return None

            root = root_input.resolve(strict=True)

            if not root.is_dir():
                return None

            if not isinstance(planned_files, (list, tuple)):
                return None

            normalized = []

            for item in planned_files:
                if not isinstance(item, str) or not item.strip():
                    return None

                relative = Path(item)

                if relative.is_absolute() or ".." in relative.parts:
                    return None

                current = root

                for part in relative.parts:
                    current = current / part
                    if current.is_symlink():
                        return None

                target = current.resolve(strict=True)
                target.relative_to(root)

                if not target.is_file():
                    return None

                normalized.append((relative.as_posix(), target))

            names = [name.casefold() for name, _ in normalized]

            if len(names) != len(set(names)):
                return None

            normalized.sort(key=lambda item: item[0].casefold())

            digest = hashlib.sha256()
            digest.update(str(root).casefold().encode("utf-8"))

            for name, target in normalized:
                content = target.read_bytes()
                digest.update(name.encode("utf-8"))
                digest.update(b"\0")
                digest.update(len(content).to_bytes(8, "big"))
                digest.update(content)

            return digest.hexdigest()

        except (OSError, RuntimeError, ValueError):
            return None

    def _make_key(self, project_dir, fingerprint, namespace):
        if not isinstance(namespace, str):
            return None

        try:
            root = str(Path(project_dir).resolve(strict=True)).casefold()
            return root, namespace, fingerprint
        except (OSError, RuntimeError, ValueError):
            return None

    def get(
        self,
        project_dir,
        planned_files,
        namespace="",
        fingerprint=None
    ):
        if not self.enabled:
            return None

        current = self.fingerprint(project_dir, planned_files)

        if current is None:
            with self._lock:
                self._stats["uncacheable"] += 1
            return None

        if fingerprint is not None and current != fingerprint:
            with self._lock:
                self._stats["misses"] += 1
            return None

        key = self._make_key(project_dir, current, namespace)

        if key is None:
            with self._lock:
                self._stats["uncacheable"] += 1
            return None

        with self._lock:
            result = self._cache.get(key)

            if result is None:
                self._stats["misses"] += 1
                return None

            self._stats["hits"] += 1
            return copy.deepcopy(result)

    def set(
        self,
        project_dir,
        planned_files,
        result,
        namespace="",
        expected_fingerprint=None
    ):
        if not self.enabled:
            return False

        if not isinstance(result, dict):
            raise ValueError("result must be a dictionary")

        if not isinstance(result.get("valid"), bool):
            raise ValueError("result must contain boolean 'valid'")

        current = self.fingerprint(project_dir, planned_files)

        if current is None:
            with self._lock:
                self._stats["uncacheable"] += 1
            return False

        if (
            expected_fingerprint is not None
            and current != expected_fingerprint
        ):
            with self._lock:
                self._stats["uncacheable"] += 1
            return False

        key = self._make_key(project_dir, current, namespace)

        if key is None:
            with self._lock:
                self._stats["uncacheable"] += 1
            return False

        safe_result = copy.deepcopy(result)

        with self._lock:
            self._cache[key] = safe_result
            self._stats["stores"] += 1

        return True

    def invalidate(self, project_dir=None):
        with self._lock:
            if project_dir is None:
                removed = len(self._cache)
                self._cache.clear()
            else:
                try:
                    root = str(
                        Path(project_dir).resolve(strict=True)
                    ).casefold()
                except (OSError, RuntimeError, ValueError):
                    return 0

                keys = [key for key in self._cache if key[0] == root]

                for key in keys:
                    del self._cache[key]

                removed = len(keys)

            self._stats["invalidations"] += removed
            return removed

    def clear(self):
        return self.invalidate()

    def stats(self):
        with self._lock:
            return {
                "version": self.VERSION,
                "enabled": self.enabled,
                "entries": len(self._cache),
                **self._stats,
            }