import json
import os
import re
import shutil
import tempfile
from pathlib import Path, PurePosixPath

from brain.ollama_client import OllamaClient
from brain.coding_system_prompt import get_system_prompt
from quality.project_validator import ProjectValidator


class CodeGenerator:
    VERSION = "1.1"
    MAX_FILES = 40
    MAX_FILE_CHARS = 100000

    def __init__(self, client=None):
        self.validator = ProjectValidator()
        self.client = client or OllamaClient(
            timeout=300,
            num_ctx=4096,
            num_predict=2048
        )

    @staticmethod
    def _project_slug(name):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Project name is required.")

        slug = re.sub(r"[^A-Za-z0-9._-]+", "_", name.strip())
        slug = slug.strip(" ._")

        if not slug or slug in (".", ".."):
            raise ValueError("Invalid project name.")

        if len(slug) > 80:
            slug = slug[:80].rstrip(" ._")

        return slug

    @staticmethod
    def _safe_relative_path(value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("File path must be a non-empty string.")

        normalized = value.strip().replace("\\", "/")

        if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
            raise ValueError("Absolute paths are not allowed: " + value)

        if ":" in normalized or "\x00" in normalized:
            raise ValueError("Invalid character in file path.")

        parts = normalized.split("/")

        if any(part in ("", ".", "..") for part in parts):
            raise ValueError("Unsafe relative path: " + value)

        for part in parts:
            if part.endswith((" ", ".")):
                raise ValueError("Windows path component is invalid: " + part)

            device_name = part.split(".")[0].upper()
            reserved = {
                "CON", "PRN", "AUX", "NUL",
                *(f"COM{i}" for i in range(1, 10)),
                *(f"LPT{i}" for i in range(1, 10))
            }

            if device_name in reserved:
                raise ValueError("Reserved Windows filename: " + part)

        return PurePosixPath(*parts)

    def validate_plan(self, plan):
        if not isinstance(plan, dict):
            raise ValueError("Plan must be an object.")

        name = plan.get("project_name")
        self._project_slug(name)

        files = plan.get("files")

        if not isinstance(files, list) or not files:
            raise ValueError("Plan must contain files.")

        if len(files) > self.MAX_FILES:
            raise ValueError("Plan exceeds maximum file count.")

        checked = []
        seen = set()

        for item in files:
            if not isinstance(item, dict):
                raise ValueError("Invalid file entry.")

            relative = self._safe_relative_path(item.get("path"))
            purpose = item.get("purpose")

            if not isinstance(purpose, str) or not purpose.strip():
                raise ValueError("Every file needs a purpose.")

            key = str(relative).casefold()

            if key in seen:
                raise ValueError("Duplicate file path: " + str(relative))

            seen.add(key)
            checked.append({
                "path": str(relative),
                "purpose": purpose.strip()
            })

        # Reject file/directory conflicts such as "src" and "src/main.py".
        paths = {item["path"].casefold() for item in checked}

        for item in checked:
            parts = item["path"].casefold().split("/")
            for index in range(1, len(parts)):
                parent = "/".join(parts[:index])
                if parent in paths:
                    raise ValueError(
                        "A planned file is also used as a directory: " + parent
                    )

        return checked

    def _build_prompt(self, plan, target_file, completed_files):
        file_list = "\n".join(
            "- {}: {}".format(item["path"], item["purpose"])
            for item in plan["files"]
        )

        completed = "\n".join(completed_files) or "(none)"

        return (
            "Generate exactly one file for a professional software project.\n"
            "Return ONLY the complete file contents.\n"
            "Do not use Markdown fences or explanations.\n"
            "Do not claim that code was executed or tested.\n"
            "Do not generate other files in this response.\n"
            "Use only the project requirements and planned architecture.\n"
            "Keep imports and interfaces consistent with the planned files.\n"
            "Do not add network access, installation, or system modifications "
            "unless explicitly required by the project plan.\n"
            "\nPROJECT:\n"
            + json.dumps({
                "project_name": plan["project_name"],
                "summary": plan.get("summary", ""),
                "requirements": plan.get("requirements", []),
                "features": plan.get("features", []),
                "tech_stack": plan.get("tech_stack", {})
            }, ensure_ascii=False, indent=2)
            + "\n\nPLANNED FILES:\n" + file_list
            + "\n\nALREADY GENERATED FILES:\n" + completed
            + "\n\nCURRENT FILE TO GENERATE:\n"
            + target_file["path"]
            + "\nPURPOSE:\n" + target_file["purpose"]
        )

    @staticmethod
    def _extract_content(response):
        if not isinstance(response, str):
            raise ValueError("Model response must be text.")

        content = response.strip()

        if not content:
            raise ValueError("Model returned an empty file.")

        # Remove a surrounding Markdown fence if the model adds one.
        match = re.fullmatch(
            r"```[^\r\n]*\r?\n(.*?)\r?\n```",
            content,
            flags=re.DOTALL
        )

        if match:
            content = match.group(1)

        if not content.strip():
            raise ValueError("Generated file is empty.")

        if len(content) > CodeGenerator.MAX_FILE_CHARS:
            raise ValueError("Generated file exceeds the size limit.")

        return content.rstrip() + "\n"

    def generate(self, plan, workspace_root, publish=True):
        stage = None
        preserve_stage = False

        try:
            if not isinstance(publish, bool):
                raise ValueError("publish must be a boolean.")

            files = self.validate_plan(plan)
            project_name = self._project_slug(plan["project_name"])

            workspace = Path(workspace_root).expanduser().resolve()

            if not workspace.exists() or not workspace.is_dir():
                raise ValueError("Workspace directory must already exist.")

            final_dir = workspace / project_name

            if final_dir.exists():
                raise FileExistsError(
                    "Project already exists; refusing to overwrite: "
                    + str(final_dir)
                )

            stage = Path(tempfile.mkdtemp(
                prefix=".nasa_build_",
                dir=str(workspace)
            ))

            generated = []

            system = get_system_prompt(
                project_context=(
                    "NASA Code Generator " + self.VERSION
                    + ". Generate one requested project file at a time."
                )
            )

            for index, item in enumerate(files, start=1):
                prompt = self._build_prompt(plan, item, generated)
                result = self.client.chat(prompt, system=system)

                if not isinstance(result, dict) or not result.get("success"):
                    error = (
                        result.get("error", "Ollama generation failed.")
                        if isinstance(result, dict)
                        else "Invalid Ollama response."
                    )
                    raise RuntimeError(
                        "Generation failed for {}: {}".format(
                            item["path"], error
                        )
                    )

                content = self._extract_content(result.get("response", ""))

                destination = stage.joinpath(*item["path"].split("/"))
                destination.parent.mkdir(parents=True, exist_ok=True)

                temporary = destination.with_name(
                    destination.name + ".tmp"
                )

                with open(temporary, "w", encoding="utf-8", newline="\n") as file:
                    file.write(content)
                    file.flush()
                    os.fsync(file.fileno())

                os.replace(str(temporary), str(destination))
                generated.append(item["path"])

                print(
                    "[{}/{}] GENERATED: {}".format(
                        index, len(files), item["path"]
                    ),
                    flush=True
                )

            validation = self.validator.validate(stage, files)

            if not isinstance(validation, dict) or not validation.get("valid"):
                issues = (
                    validation.get("issues", [])
                    if isinstance(validation, dict)
                    else ["Invalid validator response."]
                )
                details = "; ".join(str(issue) for issue in issues)
                raise RuntimeError(
                    "Project quality validation failed: " + details
                )

            if publish:
                if final_dir.exists():
                    raise FileExistsError(
                        "Project directory appeared during generation."
                    )

                os.replace(str(stage), str(final_dir))
                stage = None
                project_path = str(final_dir)
                staging_path = None
            else:
                preserve_stage = True
                project_path = str(stage)
                staging_path = str(stage)

            return {
                "success": True,
                "generator_version": self.VERSION,
                "project_name": project_name,
                "project_path": project_path,
                "final_path": str(final_dir),
                "staging_path": staging_path,
                "published": publish,
                "generated_files": generated,
                "file_count": len(generated),
                "application_execution": False
            }

        except Exception as exc:
            return {
                "success": False,
                "generator_version": self.VERSION,
                "error": str(exc),
                "error_type": type(exc).__name__,
                "application_execution": False
            }

        finally:
            if (
                stage is not None
                and stage.exists()
                and not preserve_stage
            ):
                shutil.rmtree(stage, ignore_errors=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="NASA Code Generator 1.0"
    )
    parser.add_argument(
        "--plan",
        required=True,
        help="Path to a JSON project plan."
    )
    parser.add_argument(
        "--workspace",
        default=str(Path(__file__).resolve().parents[1] / "workspace")
    )
    args = parser.parse_args()

    try:
        with open(args.plan, "r", encoding="utf-8-sig") as file:
            plan = json.load(file)

        generator = CodeGenerator()
        result = generator.generate(plan, args.workspace)

        print(json.dumps(result, ensure_ascii=False, indent=2))
        raise SystemExit(0 if result["success"] else 1)

    except Exception as exc:
        print(json.dumps({
            "success": False,
            "error": str(exc),
            "error_type": type(exc).__name__
        }, ensure_ascii=False, indent=2))
        raise SystemExit(1)