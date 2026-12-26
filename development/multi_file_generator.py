import ast
import json
import re
import uuid

from datetime import datetime, timezone
from pathlib import Path

from brain.ollama_client import OllamaClient


class MultiFileCodeGenerator:
    VERSION = "1.1"
    MAX_FILES = 100
    DEFAULT_RETRIES = 2

    SYSTEM_PROMPT = """
You are NASA 3.0 Multi-File Code Generator.

Generate professional, maintainable source code for the requested file.

Rules:
- Return only the complete source code.
- Do not use Markdown fences.
- Do not add explanations outside the source code.
- Follow the specified file purpose and project architecture.
- Use clear names, modular design and appropriate error handling.
- Keep imports consistent with the project structure.
- Do not claim that code has been executed or tested.
- Do not generate malware, credential theft or unauthorized access tools.
- Do not include destructive operations unless explicitly required
  for a legitimate, safe application and appropriately controlled.
"""

    def __init__(self, client=None, max_retries=DEFAULT_RETRIES):
        if not isinstance(max_retries, int) or not 0 <= max_retries <= 5:
            raise ValueError("max_retries must be an integer from 0 to 5.")

        self.client = client or OllamaClient(
            timeout=300,
            num_ctx=4096,
            num_predict=2048
        )
        self.max_retries = max_retries

    @staticmethod
    def _now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _validate_relative_path(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Invalid file path.")

        normalized = value.replace("\\", "/")

        if normalized.startswith("/") or ":" in normalized:
            raise ValueError("Absolute paths are forbidden.")

        parts = normalized.split("/")

        if any(part in ("", ".", "..") for part in parts):
            raise ValueError("Unsafe relative path.")

        return normalized

    @staticmethod
    def _extract_source(response):
        if not isinstance(response, str):
            raise ValueError("Model response must be text.")

        response = response.strip()

        if not response:
            raise ValueError("Model returned empty source.")

        match = re.search(
            r"```[a-zA-Z0-9_+-]*\s*(.*?)```",
            response,
            re.DOTALL
        )

        if match:
            response = match.group(1).strip()

        if not response:
            raise ValueError("Extracted source is empty.")

        return response + "\n"

    def _load_plan(self, plan_path):
        plan_path = Path(plan_path).resolve()
        workspace = (
            Path(__file__).resolve().parents[1] / "workspace"
        ).resolve()

        project_root = plan_path.parent.resolve()

        if project_root.parent != workspace:
            raise ValueError(
                "Plan must be inside a NASA workspace project directory."
            )

        try:
            uuid.UUID(project_root.name)
        except ValueError:
            raise ValueError("Invalid project directory ID.")

        if plan_path.name != "project_plan.json":
            raise ValueError("Expected project_plan.json.")

        if not plan_path.is_file():
            raise FileNotFoundError("Project plan not found.")

        plan = json.loads(plan_path.read_text(encoding="utf-8"))

        if not isinstance(plan, dict):
            raise ValueError("Project plan must be a JSON object.")

        architecture = plan.get("architecture")

        if not isinstance(architecture, dict):
            raise ValueError("Architecture is missing from plan.")

        files = architecture.get("files")

        if not isinstance(files, list) or not files:
            raise ValueError("No files found in architecture.")

        if len(files) > self.MAX_FILES:
            raise ValueError("Project exceeds maximum file count.")

        validated = []
        seen = set()

        for item in files:
            if not isinstance(item, dict):
                raise ValueError("Invalid file entry.")

            relative = self._validate_relative_path(item.get("path"))
            purpose = item.get("purpose")

            if not isinstance(purpose, str) or not purpose.strip():
                raise ValueError("File purpose is missing.")

            if relative.casefold() in seen:
                raise ValueError("Duplicate file path: " + relative)

            seen.add(relative.casefold())

            validated.append({
                "path": relative,
                "purpose": purpose.strip()
            })

        return plan, validated, project_root

    @staticmethod
    def _atomic_json_write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")

        try:
            temporary.write_text(
                json.dumps(data, ensure_ascii=False, indent=2),
                encoding="utf-8"
            )
            temporary.replace(path)
        finally:
            if temporary.exists():
                temporary.unlink()

    @staticmethod
    def _atomic_source_write(target, source):
        temporary = target.with_name(
            target.name + "." + uuid.uuid4().hex + ".tmp"
        )

        try:
            temporary.write_text(source, encoding="utf-8")

            if target.exists():
                raise FileExistsError(
                    "Refusing to overwrite existing file: " + str(target)
                )

            temporary.rename(target)
        finally:
            if temporary.exists():
                temporary.unlink()

    def _load_manifest(self, manifest_path, project_id):
        if not manifest_path.exists():
            return {
                "generator_version": self.VERSION,
                "project_id": project_id,
                "created_at": self._now(),
                "updated_at": self._now(),
                "status": "in_progress",
                "files": []
            }

        manifest = json.loads(
            manifest_path.read_text(encoding="utf-8")
        )

        if not isinstance(manifest, dict):
            raise ValueError("Generation manifest must be a JSON object.")

        if manifest.get("project_id") != project_id:
            raise ValueError("Manifest project ID mismatch.")

        if not isinstance(manifest.get("files"), list):
            raise ValueError("Manifest files field is invalid.")

        manifest["generator_version"] = self.VERSION
        return manifest

    def _save_manifest(self, path, manifest, records, files):
        manifest["files"] = [
            records[item["path"]]
            for item in files
            if item["path"] in records
        ]
        manifest["updated_at"] = self._now()
        self._atomic_json_write(path, manifest)

    def generate_project(self, plan_path):
        plan, files, project_root = self._load_plan(plan_path)

        manifest_path = project_root / "generation_manifest.json"
        manifest = self._load_manifest(manifest_path, project_root.name)

        planned_paths = {item["path"] for item in files}
        records = {}

        for record in manifest.get("files", []):
            if (
                isinstance(record, dict)
                and record.get("path") in planned_paths
            ):
                records[record["path"]] = record

        generated = 0
        skipped = 0
        failed = 0
        attempted = 0

        for index, item in enumerate(files, start=1):
            relative = item["path"]

            print(
                "[{}/{}] Processing: {}".format(
                    index, len(files), relative
                ),
                flush=True
            )

            target = (project_root / relative).resolve()

            if not target.is_relative_to(project_root):
                raise ValueError("File path escapes project workspace.")

            if target == project_root:
                raise ValueError("File target cannot be project root.")

            if target.exists():
                previous = records.get(relative, {})
                status = (
                    "generated"
                    if previous.get("status") == "generated"
                    else "skipped_existing"
                )

                records[relative] = {
                    "path": relative,
                    "status": status,
                    "attempts": previous.get("attempts", 0),
                    "updated_at": self._now()
                }

                skipped += 1
                self._save_manifest(
                    manifest_path, manifest, records, files
                )
                print("  SKIPPED: existing file preserved.", flush=True)
                continue

            prompt = {
                "project_name": plan["architecture"].get("project_name"),
                "project_description": plan["architecture"].get("description"),
                "technologies": plan["architecture"].get("technologies"),
                "architecture": plan["architecture"].get("architecture"),
                "planned_files": files,
                "current_file": {
                    "path": relative,
                    "purpose": item["purpose"]
                },
                "instruction": (
                    "Generate the complete source code for current_file only."
                )
            }

            previous_attempts = records.get(relative, {}).get("attempts", 0)
            max_attempts = self.max_retries + 1
            last_error = None
            success = False

            for attempt in range(1, max_attempts + 1):
                attempted += 1
                total_attempt = previous_attempts + attempt

                print(
                    "  ATTEMPT {}/{}".format(attempt, max_attempts),
                    flush=True
                )

                try:
                    result = self.client.chat(
                        message=json.dumps(
                            prompt, ensure_ascii=False, indent=2
                        ),
                        system=self.SYSTEM_PROMPT
                    )

                    if not isinstance(result, dict) or not result.get("success"):
                        error = (
                            result.get("error", "Unknown model error")
                            if isinstance(result, dict)
                            else "Invalid Ollama response"
                        )
                        raise RuntimeError(str(error)[:1000])

                    source = self._extract_source(result.get("response"))

                    if target.suffix.lower() == ".py":
                        ast.parse(source, filename=relative)

                    target.parent.mkdir(parents=True, exist_ok=True)

                    if not target.parent.resolve().is_relative_to(project_root):
                        raise ValueError(
                            "Directory escapes project workspace."
                        )

                    self._atomic_source_write(target, source)

                    records[relative] = {
                        "path": relative,
                        "status": "generated",
                        "attempts": total_attempt,
                        "characters": len(source),
                        "model": result.get("model"),
                        "generated_at": self._now()
                    }

                    generated += 1
                    success = True

                    print(
                        "  GENERATED: {} characters".format(len(source)),
                        flush=True
                    )
                    break

                except Exception as exc:
                    last_error = str(exc)[:1000]

                    print("  ATTEMPT FAILED:", last_error, flush=True)

                    if attempt < max_attempts:
                        continue

            if not success:
                failed += 1
                records[relative] = {
                    "path": relative,
                    "status": "failed",
                    "attempts": previous_attempts + max_attempts,
                    "error": last_error or "Unknown generation error",
                    "updated_at": self._now()
                }

                print("  FAILED: retries exhausted.", flush=True)

            self._save_manifest(
                manifest_path, manifest, records, files
            )

        all_present = True

        for item in files:
            target = (project_root / item["path"]).resolve()

            if not target.is_relative_to(project_root) or not target.is_file():
                all_present = False
                break

        if all_present:
            status = "completed"
        elif generated or skipped:
            status = "partial"
        else:
            status = "failed"

        manifest["status"] = status
        self._save_manifest(manifest_path, manifest, records, files)

        return {
            "success": all_present,
            "generator_version": self.VERSION,
            "project_id": project_root.name,
            "total_files": len(files),
            "generated": generated,
            "skipped": skipped,
            "failed": failed,
            "attempted": attempted,
            "manifest_path": str(manifest_path),
            "status": status
        }