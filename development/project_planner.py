import json
import re

from brain.ollama_client import OllamaClient
from development.project_development_engine import (
    ProjectDevelopmentEngine
)


class ProjectPlanner:
    VERSION = "1.0"

    SYSTEM_PROMPT = """
You are NASA 3.0 Project Architect.

Your task is to design professional software projects.

Return ONLY one valid JSON object.
Do not use Markdown or code fences.

Required JSON structure:
{
  "project_name": "string",
  "description": "string",
  "technologies": ["string"],
  "architecture": "string",
  "directories": ["relative/path"],
  "files": [
    {
      "path": "relative/file.py",
      "purpose": "string"
    }
  ],
  "testing_plan": ["string"]
}

Rules:
- Design a coherent and maintainable project.
- Prefer simple, reliable architecture.
- Include all essential source and test files.
- Keep file paths relative to the project root.
- Never use absolute paths or parent directory traversal.
- Do not claim that files have already been created.
- Do not include executable shell commands.
- Do not invent completed test results.
- Use the language of the user's task.
"""

    def __init__(self, client=None, engine=None):
        self.client = client or OllamaClient(
            timeout=300,
            num_ctx=4096,
            num_predict=1024
        )
        self.engine = engine or ProjectDevelopmentEngine()

    @staticmethod
    def _extract_json(response):
        if not isinstance(response, str):
            raise ValueError("Model response must be a string.")

        response = response.strip()

        fenced = re.search(
            r"```(?:json)?\s*(.*?)```",
            response,
            re.DOTALL | re.IGNORECASE
        )

        if fenced:
            response = fenced.group(1).strip()

        start = response.find("{")
        end = response.rfind("}")

        if start < 0 or end <= start:
            raise ValueError("JSON object not found.")

        return json.loads(response[start:end + 1])

    @staticmethod
    def _validate_path(path):
        if not isinstance(path, str) or not path.strip():
            raise ValueError("Invalid project path.")

        normalized = path.replace("\\", "/")

        if normalized.startswith("/") or ":" in normalized:
            raise ValueError("Absolute paths are forbidden.")

        parts = normalized.split("/")

        if any(part in ("", ".", "..") for part in parts):
            raise ValueError("Unsafe project path.")

        return normalized

    @classmethod
    def validate_plan(cls, data):
        if not isinstance(data, dict):
            raise ValueError("Plan must be a JSON object.")

        required = (
            "project_name",
            "description",
            "technologies",
            "architecture",
            "directories",
            "files",
            "testing_plan"
        )

        for field in required:
            if field not in data:
                raise ValueError(
                    "Missing required field: " + field
                )

        for field in (
            "project_name",
            "description",
            "architecture"
        ):
            value = data[field]

            if not isinstance(value, str) or not value.strip():
                raise ValueError("Invalid field: " + field)

            if len(value) > 5000:
                raise ValueError("Field too long: " + field)

        for field in ("technologies", "directories", "testing_plan"):
            value = data[field]

            if not isinstance(value, list):
                raise ValueError(field + " must be a list.")

            if len(value) > 50:
                raise ValueError(field + " contains too many items.")

            if not all(
                isinstance(item, str) and item.strip()
                for item in value
            ):
                raise ValueError("Invalid items in " + field)

        files = data["files"]

        if not isinstance(files, list) or not files:
            raise ValueError("At least one project file is required.")

        if len(files) > 100:
            raise ValueError("Too many planned files.")

        validated_files = []
        seen = set()

        for item in files:
            if not isinstance(item, dict):
                raise ValueError("Invalid file entry.")

            path = cls._validate_path(item.get("path"))
            purpose = item.get("purpose")

            if not isinstance(purpose, str) or not purpose.strip():
                raise ValueError("File purpose is required.")

            if len(purpose) > 1000:
                raise ValueError("File purpose is too long.")

            if path.casefold() in seen:
                raise ValueError("Duplicate project file: " + path)

            seen.add(path.casefold())

            validated_files.append({
                "path": path,
                "purpose": purpose.strip()
            })

        directories = [
            cls._validate_path(item)
            for item in data["directories"]
        ]

        if len({item.casefold() for item in directories}) != len(directories):
            raise ValueError("Duplicate project directory.")

        return {
            "project_name": data["project_name"].strip(),
            "description": data["description"].strip(),
            "technologies": data["technologies"],
            "architecture": data["architecture"].strip(),
            "directories": directories,
            "files": validated_files,
            "testing_plan": data["testing_plan"]
        }

    def plan_project(self, task):
        if not isinstance(task, str) or not task.strip():
            raise ValueError("Task must be a non-empty string.")

        if len(task) > 8000:
            raise ValueError("Task exceeds 8000 characters.")

        response = self.client.chat(
            message=task,
            system=self.SYSTEM_PROMPT
        )

        if not isinstance(response, dict) or not response.get("success"):
            return {
                "success": False,
                "status": "model_error",
                "error": (
                    response.get("error", "Unknown model error")
                    if isinstance(response, dict)
                    else "Invalid client response"
                )
            }

        try:
            model_plan = self._extract_json(
                response.get("response", "")
            )

            validated = self.validate_plan(model_plan)

            base_plan = self.engine.create_plan(task)

            base_plan["status"] = "architecture_planned"
            base_plan["architecture"] = validated
            base_plan["model"] = response.get("model")
            base_plan["generation_seconds"] = response.get(
                "elapsed_seconds"
            )

            storage = self.engine.save_plan(base_plan)

            return {
                "success": True,
                "planner_version": self.VERSION,
                "plan": base_plan,
                "storage": storage
            }

        except Exception as exc:
            return {
                "success": False,
                "status": "invalid_plan",
                "error": str(exc)
            }