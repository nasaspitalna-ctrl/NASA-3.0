import json
import uuid
from datetime import datetime, timezone
from pathlib import Path


class ProjectDevelopmentEngine:
    VERSION = "1.0"

    def __init__(self, workspace=None):
        root = Path(__file__).resolve().parents[1]
        self.workspace = Path(
            workspace or root / "workspace"
        ).resolve()

        self.workspace.mkdir(parents=True, exist_ok=True)

    def create_plan(self, task):
        if not isinstance(task, str):
            raise TypeError("Task must be a string.")

        task = task.strip()

        if not task:
            raise ValueError("Task cannot be empty.")

        if len(task) > 8000:
            raise ValueError("Task exceeds 8000 characters.")

        project_id = str(uuid.uuid4())

        return {
            "success": True,
            "engine": "ProjectDevelopmentEngine",
            "version": self.VERSION,
            "project_id": project_id,
            "created_at": datetime.now(
                timezone.utc
            ).isoformat(),
            "task": task,
            "status": "planned",
            "stages": [
                {
                    "name": "requirements_analysis",
                    "status": "pending"
                },
                {
                    "name": "architecture_design",
                    "status": "pending"
                },
                {
                    "name": "file_planning",
                    "status": "pending"
                },
                {
                    "name": "code_generation",
                    "status": "pending"
                },
                {
                    "name": "integration",
                    "status": "pending"
                },
                {
                    "name": "quality_assurance",
                    "status": "pending"
                },
                {
                    "name": "testing",
                    "status": "pending"
                },
                {
                    "name": "release",
                    "status": "pending"
                }
            ]
        }

    def save_plan(self, plan):
        if not isinstance(plan, dict):
            raise TypeError("Plan must be a dictionary.")

        project_id = plan.get("project_id")

        if not isinstance(project_id, str):
            raise ValueError("Invalid project ID.")

        if not project_id or len(project_id) > 64:
            raise ValueError("Invalid project ID.")

        if any(c not in "0123456789abcdef-" for c in project_id):
            raise ValueError("Invalid project ID format.")

        destination = (
            self.workspace / project_id / "project_plan.json"
        )

        destination.parent.mkdir(
            parents=True,
            exist_ok=False
        )

        temporary = destination.with_suffix(".tmp")

        try:
            temporary.write_text(
                json.dumps(
                    plan,
                    ensure_ascii=False,
                    indent=2
                ),
                encoding="utf-8"
            )

            temporary.replace(destination)

        except Exception:
            if temporary.exists():
                temporary.unlink()
            raise

        return {
            "success": True,
            "project_id": project_id,
            "plan_path": str(destination),
            "status": "saved"
        }

    def create_project(self, task):
        plan = self.create_plan(task)
        result = self.save_plan(plan)

        return {
            "success": True,
            "engine_version": self.VERSION,
            "plan": plan,
            "storage": result
        }