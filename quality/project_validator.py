import ast
from pathlib import Path

from quality.validation_cache import ValidationCache


class ProjectValidator:
    """Static validation for generated Python projects."""

    VERSION = "1.0"

    def __init__(self, cache=None):
        self.cache = cache if cache is not None else ValidationCache()

    def validate(self, project_dir, planned_files):
        root = Path(project_dir).resolve()

        if not root.exists() or not root.is_dir():
            return {
                "valid": False,
                "issues": ["Project directory does not exist."],
                "checked_files": 0
            }

        issues = []
        checked = 0
        planned = set()

        for item in planned_files:
            path = item.get("path") if isinstance(item, dict) else item
            if isinstance(path, str):
                planned.add(path.replace("\\", "/").casefold())

        cache_files = sorted(planned)
        cache_fingerprint = None
        cache_available = False

        try:
            cache_fingerprint = self.cache.fingerprint(
                project_dir, cache_files
            )

            if cache_fingerprint is not None:
                cache_available = True
                cached = self.cache.get(
                    project_dir,
                    cache_files,
                    namespace=self.VERSION,
                    fingerprint=cache_fingerprint
                )

                if cached is not None:
                    return cached

        except Exception:
            cache_available = False

        for relative in sorted(planned):
            file_path = root.joinpath(*relative.split("/"))

            try:
                resolved = file_path.resolve()
                resolved.relative_to(root)
            except (ValueError, OSError):
                issues.append("Unsafe project path: " + relative)
                continue

            if not resolved.is_file():
                issues.append("Missing planned file: " + relative)
                continue

            try:
                content = resolved.read_text(encoding="utf-8-sig")
            except (OSError, UnicodeError) as exc:
                issues.append(
                    "Cannot read {}: {}".format(relative, exc)
                )
                continue

            checked += 1

            if not content.strip():
                if resolved.name != "__init__.py":
                    issues.append("Empty file: " + relative)
                    continue

            if resolved.suffix.lower() == ".py":
                try:
                    tree = ast.parse(content, filename=relative)
                except SyntaxError as exc:
                    issues.append(
                        "Python syntax error in {} at line {}: {}".format(
                            relative, exc.lineno, exc.msg
                        )
                    )
                    continue

                self._check_project_imports(
                    tree, relative, planned, issues
                )

        result = {
            "valid": not issues,
            "issues": issues,
            "checked_files": checked,
            "validator_version": self.VERSION
        }

        if cache_available:
            try:
                self.cache.set(
                    project_dir,
                    cache_files,
                    result,
                    namespace=self.VERSION,
                    expected_fingerprint=cache_fingerprint
                )
            except Exception:
                pass

        return result

    @staticmethod
    def _check_project_imports(tree, current_file, planned, issues):
        """Check imports only within packages declared by the project."""

        package_roots = set()

        for path in planned:
            parts = path.split("/")
            if len(parts) > 1:
                package_roots.add(parts[0].removesuffix(".py"))

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    ProjectValidator._validate_import(
                        alias.name, current_file, planned,
                        package_roots, issues, node.lineno
                    )

            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                if node.module:
                    ProjectValidator._validate_import(
                        node.module, current_file, planned,
                        package_roots, issues, node.lineno
                    )

    @staticmethod
    def _validate_import(
        module, current_file, planned, package_roots, issues, line
    ):
        parts = module.split(".")
        root = parts[0]

        if root not in package_roots:
            return

        module_path = "/".join(parts)
        candidates = {
            module_path + ".py",
            module_path + "/__init__.py"
        }

        if not candidates.intersection(planned):
            issues.append(
                "Unresolved project import '{}' in {} at line {}".format(
                    module, current_file, line
                )
            )