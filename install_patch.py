from pathlib import Path
import shutil
from datetime import datetime

root = Path(r"C:\HttpLab\NASA\NASA_3_0")
pipeline = root / "development" / "development_pipeline.py"
backup_dir = root / "backups" / ("before_integration_qa_patch_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
backup_dir.mkdir(parents=True, exist_ok=False)

source = pipeline.read_text(encoding="utf-8-sig")
original = source

def replace_once(old, new, label):
    global source
    count = source.count(old)
    if count != 1:
        raise RuntimeError("{} anchor count was {}, expected exactly 1".format(label, count))
    source = source.replace(old, new, 1)

replace_once(
    "from quality.project_validator import ProjectValidator\n",
    "from quality.project_validator import ProjectValidator\n"
    "from quality.integration_validator import IntegrationValidator\n"
    "from quality.test_runner import TestRunner\n",
    "imports"
)
replace_once('    VERSION = "1.1"\n', '    VERSION = "1.2"\n', "pipeline version")
# Keep the existing pipeline regression test aligned with the new version.
test_file = root / "tests" / "test_development_pipeline.py"
if test_file.exists():
    shutil.copy2(test_file, backup_dir / test_file.name)
    test_source = test_file.read_text(encoding="utf-8-sig")
    old_assertion = 'self.assertEqual(saved["pipeline_version"], "1.1")'
    if old_assertion in test_source:
        test_source = test_source.replace(
            old_assertion,
            'self.assertEqual(saved["pipeline_version"], "1.2")',
            1
        )
        test_file.write_text(test_source, encoding="utf-8", newline="\n")

replace_once(
    "        validator=None,\n        repair_engine=None,",
    "        validator=None,\n        integration_validator=None,\n        test_runner=None,\n        test_execution_approved=False,\n        repair_engine=None,",
    "constructor arguments"
)
replace_once(
    "        self.validator = validator or ProjectValidator()\n",
    "        self.validator = validator or ProjectValidator()\n"
    "        self.integration_validator = integration_validator or IntegrationValidator()\n"
    "        self.test_runner = test_runner or TestRunner()\n"
    "        if not isinstance(test_execution_approved, bool):\n"
    "            raise ValueError('test_execution_approved must be a boolean.')\n"
    "        self.test_execution_approved = test_execution_approved\n",
    "QA initialization"
)
replace_once(
    '            "validation": None,\n            "repairs": [],',
    '            "validation": None,\n'
    '            "integration_validation": None,\n'
    '            "test_execution": None,\n'
    '            "quality_summary": None,\n'
    '            "repairs": [],',
    "report fields"
)
replace_once(
    '            # Stage 5: Publish only after independent QA passes.\n'
    '            report["stage"] = "publication"\n',
    '            # Stage 5: Static cross-module integration QA.\n'
    '            report["stage"] = "integration_validation"\n'
    '            integration = self.integration_validator.validate(stage, planned_files)\n'
    '            if not isinstance(integration, dict) or not isinstance(integration.get("issues", []), list):\n'
    '                raise RuntimeError("Integration validator returned invalid data.")\n'
    '            report["integration_validation"] = integration\n'
    '            if not integration.get("valid"):\n'
    '                report["status"] = "needs_review"\n'
    '                raise RuntimeError("Cross-module integration validation failed; staging preserved.")\n'
    '\n'
    '            # Stage 6: Run planned unit tests only with explicit approval.\n'
    '            report["stage"] = "test_execution"\n'
    '            test_result = self.test_runner.run(\n'
    '                stage, planned_files, approved=self.test_execution_approved\n'
    '            )\n'
    '            if not isinstance(test_result, dict):\n'
    '                raise RuntimeError("Test runner returned invalid data.")\n'
    '            report["test_execution"] = test_result\n'
    '            if test_result.get("status") not in ("passed", "skipped"):\n'
    '                report["status"] = "needs_review"\n'
    '                raise RuntimeError("Tests were not successfully completed; staging preserved.")\n'
    '            report["quality_summary"] = {\n'
    '                "project_validation": "passed",\n'
    '                "integration_validation": "passed",\n'
    '                "tests": test_result.get("status"),\n'
    '                "test_execution_approved": self.test_execution_approved\n'
    '            }\n'
    '\n'
    '            # Stage 7: Publish only after QA passes.\n'
    '            report["stage"] = "publication"\n',
    "publication gate"
)

# Preserve a byte-for-byte backup before replacing the source.
shutil.copy2(pipeline, backup_dir / pipeline.name)
validator = root / "quality" / "integration_validator.py"
runner = root / "quality" / "test_runner.py"
shutil.copy2(validator, backup_dir / validator.name) if validator.exists() else None
shutil.copy2(runner, backup_dir / runner.name) if runner.exists() else None

tmp = pipeline.with_suffix(".py.nasa_tmp")
tmp.write_text(source, encoding="utf-8", newline="\n")
tmp.replace(pipeline)

print("PATCH INSTALLED")
print("Backup:", backup_dir)
print("Pipeline:", pipeline)
print("Version: 1.2")
print("Test execution approval default: False")
