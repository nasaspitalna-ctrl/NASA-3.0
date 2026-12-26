import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from brain.ollama_client import OllamaClient
from brain.coding_system_prompt import get_system_prompt


class ProjectAnalyzer:
    VERSION = "1.1"
    MAX_DESCRIPTION_LENGTH = 12000
    MAX_FILES = 40

    def __init__(self, client=None):
        self.client = client or OllamaClient(
            timeout=300,
            num_ctx=4096,
            num_predict=1024
        )

    def _build_prompt(self, description, project_type, constraints):
        schema = {
            "project_name": "string",
            "summary": "string",
            "requirements": ["string"],
            "features": ["string"],
            "tech_stack": {
                "language": "string",
                "framework": "string",
                "database": "string"
            },
            "files": [
                {"path": "relative/path.py", "purpose": "string"}
            ],
            "milestones": ["string"],
            "assumptions": ["string"],
            "risks": ["string"]
        }

        return (
            "You are a professional software project analyst.\n"
            "Analyze the user's requested application, not the internal NASA tools.\n"
            "Return ONLY one valid JSON object without Markdown fences.\n"
            "Use this exact structure:\n"
            + json.dumps(schema, ensure_ascii=False, indent=2)
            + "\nPROJECT NAMING RULES:\n"
            "- Name the application requested by the user.\n"
            "- Never use NASA, Project Analyzer or internal tool names "
            "unless the user explicitly requests them.\n"
            "- Do not confuse the analysis tool with the requested application.\n"
            "- Use a short, descriptive project name.\n"
            "\nENGINEERING RULES:\n"
            "- Do not generate source code.\n"
            "- Do not claim files were created or tests executed.\n"
            "- Use relative paths only.\n"
            "- Never propose absolute paths or path traversal.\n"
            "- Plan between 1 and 40 files.\n"
            "- Every file must have a clear purpose.\n"
            "- Requirements, features, files and milestones must be relevant.\n"
            "\nPROJECT TYPE:\n" + project_type
            + "\n\nUSER REQUIREMENTS:\n" + description
            + "\n\nADDITIONAL CONSTRAINTS:\n"
            + json.dumps(constraints or {}, ensure_ascii=False)
        )

    @staticmethod
    def _extract_json(response):
        if not isinstance(response, str) or not response.strip():
            raise ValueError("Model returned an empty response.")

        text = response.strip()
        text = re.sub(
            r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE
        )
        text = re.sub(r"\s*```$", "", text)

        decoder = json.JSONDecoder()
        start = text.find("{")

        if start < 0:
            raise ValueError("No JSON object found.")

        try:
            result, _ = decoder.raw_decode(text[start:])
        except json.JSONDecodeError as exc:
            raise ValueError("Invalid JSON: " + str(exc)) from exc

        if not isinstance(result, dict):
            raise ValueError("JSON root must be an object.")

        return result

    @staticmethod
    def _require_string(data, key):
        value = data.get(key)

        if not isinstance(value, str) or not value.strip():
            raise ValueError("Invalid string field: " + key)

        return value.strip()

    @staticmethod
    def _require_string_list(data, key):
        value = data.get(key)

        if not isinstance(value, list):
            raise ValueError("Field must be a list: " + key)

        if any(not isinstance(x, str) or not x.strip() for x in value):
            raise ValueError("Invalid list item: " + key)

        return [x.strip() for x in value]

    @staticmethod
    def _validate_relative_path(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("File path must be a non-empty string.")

        path = value.strip().replace("\\", "/")

        if path.startswith("/") or re.match(r"^[A-Za-z]:", path):
            raise ValueError("Absolute paths are not allowed.")

        if any(part in ("", ".", "..") for part in path.split("/")):
            raise ValueError("Unsafe relative path: " + value)

        if "\x00" in path:
            raise ValueError("Null byte in path.")

        return path

    def validate_plan(self, data):
        if not isinstance(data, dict):
            raise ValueError("Plan must be an object.")

        plan = {
            "project_name": self._require_string(data, "project_name"),
            "summary": self._require_string(data, "summary"),
            "requirements": self._require_string_list(data, "requirements"),
            "features": self._require_string_list(data, "features"),
            "tech_stack": {},
            "files": [],
            "milestones": self._require_string_list(data, "milestones"),
            "assumptions": self._require_string_list(data, "assumptions"),
            "risks": self._require_string_list(data, "risks")
        }

        tech = data.get("tech_stack")

        if not isinstance(tech, dict):
            raise ValueError("tech_stack must be an object.")

        for key in ("language", "framework", "database"):
            value = tech.get(key, "")

            if not isinstance(value, str):
                raise ValueError("Invalid technology field: " + key)

            plan["tech_stack"][key] = value.strip()

        files = data.get("files")

        if not isinstance(files, list) or not files:
            raise ValueError("At least one file is required.")

        if len(files) > self.MAX_FILES:
            raise ValueError("Too many planned files.")

        seen = set()

        for item in files:
            if not isinstance(item, dict):
                raise ValueError("Invalid file entry.")

            path = self._validate_relative_path(item.get("path"))
            purpose = item.get("purpose")

            if not isinstance(purpose, str) or not purpose.strip():
                raise ValueError("File purpose is required.")

            normalized = path.casefold()

            if normalized in seen:
                raise ValueError("Duplicate planned file: " + path)

            seen.add(normalized)

            plan["files"].append({
                "path": path,
                "purpose": purpose.strip()
            })

        return plan

    def validate_consistency(self, plan, description):
        issues = []

        internal_names = (
            "project analyzer",
            "nasa project analyzer",
            "nasa coding intelligence"
        )

        project_name = plan["project_name"].casefold()
        description_lower = description.casefold()

        if (
            any(name in project_name for name in internal_names)
            and not any(name in description_lower for name in internal_names)
        ):
            issues.append(
                "Project name references an internal NASA component."
            )

        if not plan["requirements"]:
            issues.append("Requirements are missing.")

        if not plan["features"]:
            issues.append("Features are missing.")

        if not plan["milestones"]:
            issues.append("Milestones are missing.")

        source_extensions = (
            ".py", ".js", ".ts", ".cs", ".java",
            ".cpp", ".c", ".go", ".rs"
        )

        source_files = [
            item for item in plan["files"]
            if item["path"].lower().endswith(source_extensions)
        ]

        if not source_files:
            issues.append("No source code files planned.")

        return {
            "valid": not issues,
            "issues": issues
        }

    def analyze(self, description, project_type="application", constraints=None):
        if not isinstance(description, str) or not description.strip():
            return {
                "success": False,
                "error": "Project description is required."
            }

        if len(description) > self.MAX_DESCRIPTION_LENGTH:
            return {
                "success": False,
                "error": "Project description is too long."
            }

        if not isinstance(project_type, str) or not project_type.strip():
            return {
                "success": False,
                "error": "Invalid project type."
            }

        if constraints is not None and not isinstance(constraints, dict):
            return {
                "success": False,
                "error": "Constraints must be an object."
            }

        try:
            system = get_system_prompt(
                project_context="Project Analyzer version " + self.VERSION
            )

            prompt = self._build_prompt(
                description.strip(),
                project_type.strip(),
                constraints
            )

            result = self.client.chat(prompt, system=system)

            if not isinstance(result, dict) or not result.get("success"):
                error = (
                    result.get("error", "Ollama request failed.")
                    if isinstance(result, dict)
                    else "Invalid Ollama response."
                )
                return {"success": False, "error": error}

            raw_plan = self._extract_json(result.get("response", ""))
            plan = self.validate_plan(raw_plan)

            consistency = self.validate_consistency(
                plan, description.strip()
            )

            if not consistency["valid"]:
                return {
                    "success": False,
                    "error": "Project plan consistency check failed.",
                    "issues": consistency["issues"]
                }

            return {
                "success": True,
                "analyzer_version": self.VERSION,
                "model": result.get("model", "unknown"),
                "plan": plan,
                "validation": consistency
            }

        except Exception as exc:
            return {
                "success": False,
                "error": str(exc),
                "error_type": type(exc).__name__
            }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="NASA Project Analyzer 1.1"
    )
    parser.add_argument("--description", required=True)
    parser.add_argument("--type", default="application")
    args = parser.parse_args()

    analyzer = ProjectAnalyzer()
    result = analyzer.analyze(args.description, args.type)

    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["success"] else 1)