from pathlib import Path
from datetime import datetime
import shutil
import py_compile

path = Path(r"C:\HttpLab\NASA\NASA_3_0\android\android_security_analyzer.py")
source = path.read_text(encoding="utf-8-sig")

start = source.index("class ManifestAnalyzer:")
end = source.index("\n\nclass StaticSecurityScanner:", start)

new_class = r'''
class ManifestAnalyzer:
    """Parse AAPT's textual AndroidManifest tree."""

    COMPONENT_TYPES = {"activity", "activity-alias", "service", "receiver", "provider"}

    ATTRIBUTE_IDS = {
        "name": "0x01010003",
        "exported": "0x01010010",
        "debuggable": "0x0101000f",
        "allowBackup": "0x01010280",
        "usesCleartextTraffic": "0x010104ec"
    }

    def __init__(self, aapt):
        self.aapt = aapt

    @staticmethod
    def _element_blocks(manifest):
        lines = manifest.splitlines()
        for index, line in enumerate(lines):
            match = re.match(r"^(\s*)E:\s+([A-Za-z0-9_-]+)", line)
            if not match:
                continue

            indent = len(match.group(1))
            element = match.group(2)
            block = []

            for following in lines[index + 1:]:
                next_element = re.match(
                    r"^(\s*)E:\s+([A-Za-z0-9_-]+)", following
                )
                if next_element and len(next_element.group(1)) <= indent:
                    break
                block.append(following)

            yield element, block

    @staticmethod
    def _attribute(block, attribute_id):
        target = attribute_id.lower()

        for line in block:
            match = re.search(
                r"\((0x[0-9a-fA-F]+)\)", line
            )
            if not match or match.group(1).lower() != target:
                continue

            value = re.search(r'="([^"]*)"', line)
            if value:
                return value.group(1)

            boolean = re.search(
                r"\(type 0x12\)(0x[0-9a-fA-F]+)", line
            )
            if boolean:
                return boolean.group(1).lower()

        return None

    @staticmethod
    def _is_true(value):
        return value in ("0xffffffff", "0x1", "true", "True")

    def analyze(self, apk):
        findings = []
        badging = run_aapt(self.aapt, apk, "badging")
        manifest = run_aapt(
            self.aapt, apk, "xmltree", "AndroidManifest.xml"
        )

        if not manifest:
            return {
                "available": False,
                "package": None,
                "permissions": [],
                "permission_count": 0,
                "components": [],
                "findings": [],
                "note": "AAPT manifest extraction unavailable"
            }

        package = None
        if badging:
            match = re.search(
                r"^package: name='([^']+)'",
                badging,
                re.MULTILINE
            )
            if match:
                package = match.group(1)

        permissions = set()
        if badging:
            permissions.update(re.findall(
                r"^uses-permission(?:-sdk-\d+)?: name='([^']+)'",
                badging,
                re.MULTILINE
            ))

        components = []
        application_block = []

        for element, block in self._element_blocks(manifest):
            if element == "application":
                application_block = block

            if element == "uses-permission" or element.startswith(
                "uses-permission-"
            ):
                name = self._attribute(
                    block, self.ATTRIBUTE_IDS["name"]
                )
                if name:
                    permissions.add(name)

            if element in self.COMPONENT_TYPES:
                name = self._attribute(
                    block, self.ATTRIBUTE_IDS["name"]
                )
                exported_value = self._attribute(
                    block, self.ATTRIBUTE_IDS["exported"]
                )

                exported = None
                if exported_value is not None:
                    exported = self._is_true(exported_value)

                components.append({
                    "type": element,
                    "name": name,
                    "exported": exported
                })

        attributes = {}
        for attribute in ("debuggable", "allowBackup", "usesCleartextTraffic"):
            value = self._attribute(
                application_block,
                self.ATTRIBUTE_IDS[attribute]
            )
            attributes[attribute] = (
                self._is_true(value) if value is not None else None
            )

        checks = [
            (
                "debuggable",
                "ANDROID_DEBUGGABLE",
                "HIGH",
                "Debuggable application configuration is enabled.",
                "Disable debugging in release builds."
            ),
            (
                "usesCleartextTraffic",
                "ANDROID_CLEARTEXT",
                "MEDIUM",
                "Cleartext traffic is explicitly permitted.",
                "Review network security configuration and require HTTPS."
            ),
            (
                "allowBackup",
                "ANDROID_BACKUP",
                "LOW",
                "Application backup is enabled.",
                "Review backup rules and sensitive-data exclusions."
            )
        ]

        for attribute, finding_id, severity, title, recommendation in checks:
            if attributes[attribute] is True:
                findings.append({
                    "id": finding_id,
                    "severity": severity,
                    "confidence": "MEDIUM",
                    "title": title,
                    "evidence": "AndroidManifest.xml application attribute",
                    "recommendation": recommendation,
                    "verification": "Review the effective release configuration."
                })

        exported_components = [
            item for item in components if item["exported"] is True
        ]

        return {
            "available": True,
            "package": package,
            "permissions": sorted(permissions),
            "permission_count": len(permissions),
            "components": components,
            "component_count": len(components),
            "exported_component_count": len(exported_components),
            "attributes": attributes,
            "findings": findings
        }
'''

updated = source[:start] + new_class + source[end:]

backup = path.with_name(
    path.name + ".backup_manifest_1_2_" +
    datetime.now().strftime("%Y%m%d_%H%M%S")
)
shutil.copy2(path, backup)

temp = path.with_suffix(".tmp")
temp.write_text(updated, encoding="utf-8")
py_compile.compile(str(temp), doraise=True)
temp.replace(path)
py_compile.compile(str(path), doraise=True)

print("MANIFEST ANALYZER 1.2: INSTALLED")
print("BACKUP:", backup)
print("SYNTAX: PASS")