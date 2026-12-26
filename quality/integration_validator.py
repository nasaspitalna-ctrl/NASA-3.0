import ast
from pathlib import Path


class IntegrationValidator:
    """Static cross-module checks for planned Python files."""

    VERSION = "1.0"

    @staticmethod
    def _planned_paths(planned_files):
        result = set()
        for item in planned_files:
            value = item.get("path") if isinstance(item, dict) else item
            if isinstance(value, str):
                normalized = value.replace("\\", "/").strip("/")
                if normalized and not normalized.startswith("../"):
                    result.add(normalized.casefold())
        return result

    @staticmethod
    def _module_name(path):
        value = path[:-3] if path.endswith(".py") else path
        if value.endswith("/__init__"):
            value = value[:-9]
        return value.replace("/", ".").casefold()

    def validate(self, project_dir, planned_files):
        root = Path(project_dir).resolve()
        issues = []
        warnings = []
        planned = self._planned_paths(planned_files)
        module_symbols = {}
        parsed = {}

        if not root.is_dir():
            return {
                "valid": False, "issues": ["Project directory does not exist."],
                "warnings": [], "checked_modules": 0,
                "validator_version": self.VERSION
            }

        for relative in sorted(planned):
            if not relative.endswith(".py"):
                continue
            target = root.joinpath(*relative.split("/"))
            try:
                resolved = target.resolve()
                resolved.relative_to(root)
            except (OSError, ValueError):
                issues.append("Unsafe Python path: " + relative)
                continue
            if target.is_symlink() or not resolved.is_file():
                issues.append("Missing or unsafe Python file: " + relative)
                continue
            try:
                source = resolved.read_text(encoding="utf-8-sig")
                tree = ast.parse(source, filename=relative)
            except (OSError, UnicodeError) as exc:
                issues.append("Cannot read {}: {}".format(relative, exc))
                continue
            except SyntaxError as exc:
                issues.append("Syntax error in {} at line {}: {}".format(
                    relative, exc.lineno, exc.msg
                ))
                continue

            parsed[relative] = tree
            module = self._module_name(relative)
            symbols = set()
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    symbols.add(node.name)
            module_symbols[module] = symbols

        # Map local module names to planned module files.
        module_lookup = {}
        for relative in parsed:
            module_lookup[self._module_name(relative)] = relative
            if relative.endswith("/__init__.py"):
                package = self._module_name(relative)
                module_lookup[package] = relative

        for relative, tree in parsed.items():
            imports = []
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    imports.append((node.module.casefold(), node.names, node.lineno))
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.append((alias.name.casefold(), [], node.lineno))

            imported_symbols = {}
            for module, aliases, line in imports:
                if module not in module_lookup:
                    continue
                target_file = module_lookup[module]
                available = module_symbols.get(module, set())
                for alias in aliases:
                    if alias.name != "*" and alias.name not in available:
                        issues.append(
                            "Missing imported symbol '{}' from '{}' in {} at line {}".format(
                                alias.name, module, relative, line
                            )
                        )
                    if alias.name != "*":
                        imported_symbols[alias.asname or alias.name] = (module, alias.name)

            # Check direct calls to imported names and obvious instance method calls.
            class_methods = {}
            for module, tree2 in parsed.items():
                methods = {}
                for node in tree2.body:
                    if isinstance(node, ast.ClassDef):
                        methods[node.name] = {
                            child.name for child in node.body
                            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                        }
                if methods:
                    class_methods[self._module_name(module)] = methods

            class_instances = {}
            for node in ast.walk(tree):
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    value = node.value
                    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                    if isinstance(value, ast.Call) and isinstance(value.func, ast.Name):
                        local_name = value.func.id
                        imported = imported_symbols.get(local_name)
                        if imported:
                            mod, symbol = imported
                            methods = class_methods.get(mod, {}).get(symbol)
                            if methods:
                                for target in targets:
                                    if isinstance(target, ast.Name):
                                        class_instances[target.id] = (methods, relative, node.lineno)

            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name):
                        imported = imported_symbols.get(node.func.id)
                        if imported:
                            mod, symbol = imported
                            if symbol not in module_symbols.get(mod, set()):
                                issues.append(
                                    "Unresolved call '{}' in {} at line {}".format(
                                        node.func.id, relative, node.lineno
                                    )
                                )
                    elif isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
                        receiver = node.func.value.id
                        if receiver in class_instances:
                            methods, _, _ = class_instances[receiver]
                            if node.func.attr not in methods:
                                issues.append(
                                    "Unknown method '{}.{}' in {} at line {}".format(
                                        receiver, node.func.attr, relative, node.lineno
                                    )
                                )

        return {
            "valid": not issues,
            "issues": sorted(set(issues)),
            "warnings": warnings,
            "checked_modules": len(parsed),
            "validator_version": self.VERSION
        }
