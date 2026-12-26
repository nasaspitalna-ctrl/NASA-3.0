from pathlib import Path
from datetime import datetime
import shutil
import py_compile

path = Path(r"C:\HttpLab\NASA\NASA_3_0\android\android_security_analyzer.py")
source = path.read_text(encoding="utf-8-sig")

start = source.index("def run_aapt(")
end = source.index("\n\nclass APKInspector:", start)

new_function = '''def run_aapt(aapt, apk, *arguments):
    """Run AAPT dump commands using the correct argument order."""
    if not aapt or not arguments:
        return None

    command = arguments[0]
    extra = list(arguments[1:])

    try:
        if command == "xmltree":
            cmd = [aapt, "dump", "xmltree", str(apk), *extra]
        else:
            cmd = [aapt, "dump", command, str(apk), *extra]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            shell=False
        )

        if result.returncode == 0:
            return result.stdout

    except (OSError, subprocess.SubprocessError):
        pass

    return None
'''

updated = source[:start] + new_function + source[end:]

backup = path.with_name(
    path.name + ".backup_run_aapt_" +
    datetime.now().strftime("%Y%m%d_%H%M%S")
)
shutil.copy2(path, backup)

temp = path.with_suffix(".tmp")
temp.write_text(updated, encoding="utf-8")
py_compile.compile(str(temp), doraise=True)
temp.replace(path)
py_compile.compile(str(path), doraise=True)

print("RUN_AAPT PATCH: PASS")
print("BACKUP:", backup)
print("SYNTAX: PASS")