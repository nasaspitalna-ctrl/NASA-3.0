import argparse
import hashlib
import html
import json
import re
import shutil
import subprocess
import zipfile

from datetime import datetime, timezone
from pathlib import Path


VERSION = "1.0.0"


def sha256_file(path):
    digest = hashlib.sha256()

    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def find_aapt():
    sdk = Path.home() / "AppData" / "Local" / "Android" / "Sdk"
    build_tools = sdk / "build-tools"

    if build_tools.exists():
        candidates = sorted(
            build_tools.iterdir(),
            key=lambda p: p.name,
            reverse=True
        )

        for directory in candidates:
            executable = directory / "aapt.exe"
            if executable.is_file():
                return str(executable)

    return shutil.which("aapt")


def run_aapt(aapt, apk, *arguments):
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


class APKInspector:

    def inspect(self, apk):
        result = {
            "file": apk.name,
            "size_bytes": apk.stat().st_size,
            "sha256": sha256_file(apk),
            "valid_zip": False,
            "manifest_present": False,
            "dex_files": [],
            "native_libraries": [],
            "xml_resources": [],
            "errors": []
        }

        try:
            with zipfile.ZipFile(apk, "r") as archive:
                if archive.testzip() is not None:
                    result["errors"].append("ZIP integrity check failed")
                    return result

                names = archive.namelist()
                result["valid_zip"] = True

                result["manifest_present"] = (
                    "AndroidManifest.xml" in names
                )

                result["dex_files"] = [
                    name for name in names
                    if re.fullmatch(r"classes\d*\.dex", name)
                ]

                result["native_libraries"] = [
                    name for name in names
                    if name.startswith("lib/") and name.endswith(".so")
                ]

                result["xml_resources"] = [
                    name for name in names
                    if name.startswith("res/xml/")
                    and name.endswith(".xml")
                ]

        except (OSError, zipfile.BadZipFile) as exc:
            result["errors"].append(type(exc).__name__)

        return result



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


class StaticSecurityScanner:

    PATTERNS = [
        (
            "HTTP_URL_LITERAL",
            rb"http://[A-Za-z0-9._:/?&=%-]{4,}",
            "LOW",
            "HTTP URL literals detected",
            "Review whether any endpoint transmits sensitive information without TLS."
        ),
        (
            "TRUST_ALL_INDICATOR",
            rb"TrustAll|ALLOW_ALL_HOSTNAME_VERIFIER",
            "MEDIUM",
            "Potential permissive certificate validation indicator",
            "Review the associated implementation and enforce certificate validation."
        ),
        (
            "WEBVIEW_DEBUG_INDICATOR",
            rb"setWebContentsDebuggingEnabled",
            "INFO",
            "WebView debugging API reference detected",
            "Verify that debugging is disabled in release builds."
        ),
        (
            "WEAK_HASH_INDICATOR",
            rb"MD5|SHA-1",
            "INFO",
            "Weak hash algorithm reference detected",
            "Check the usage context. Prefer modern cryptographic algorithms where appropriate."
        ),
        (
            "INSECURE_RANDOM_INDICATOR",
            rb"java/util/Random",
            "INFO",
            "Non-cryptographic random generator reference detected",
            "Verify that this is not used for security-sensitive values."
        )
    ]

    SECRET_PATTERN = re.compile(
        rb"(password|client_secret|access_token|api_key)\s*[:=]\s*['\"]",
        re.IGNORECASE
    )

    def scan(self, apk):
        findings = []

        try:
            with zipfile.ZipFile(apk, "r") as archive:
                dex_files = [
                    name for name in archive.namelist()
                    if re.fullmatch(r"classes\d*\.dex", name)
                ]

                counts = {item[0]: 0 for item in self.PATTERNS}
                secret_indicator_count = 0

                for name in dex_files:
                    with archive.open(name) as stream:
                        while True:
                            chunk = stream.read(1024 * 1024)
                            if not chunk:
                                break

                            for item in self.PATTERNS:
                                counts[item[0]] += len(
                                    re.findall(item[1], chunk, re.IGNORECASE)
                                )

                            secret_indicator_count += len(
                                self.SECRET_PATTERN.findall(chunk)
                            )

                for item in self.PATTERNS:
                    finding_id, _, severity, title, recommendation = item
                    count = counts[finding_id]

                    if count:
                        findings.append({
                            "id": finding_id,
                            "severity": severity,
                            "confidence": "LOW",
                            "title": title,
                            "occurrences": count,
                            "evidence": "DEX string indicator; implementation not confirmed",
                            "recommendation": recommendation,
                            "verification": "Inspect the corresponding code path."
                        })

                if secret_indicator_count:
                    findings.append({
                        "id": "POSSIBLE_SECRET_ASSIGNMENT",
                        "severity": "MEDIUM",
                        "confidence": "LOW",
                        "title": "Possible hardcoded secret assignments",
                        "occurrences": secret_indicator_count,
                        "evidence": "Pattern count only; secret values were not extracted.",
                        "recommendation": "Review configuration and use secure secret management.",
                        "verification": "Determine whether matched strings are real secrets or test data."
                    })

        except (OSError, zipfile.BadZipFile):
            findings.append({
                "id": "DEX_SCAN_ERROR",
                "severity": "INFO",
                "confidence": "HIGH",
                "title": "DEX scan could not be completed",
                "recommendation": "Verify APK integrity."
            })

        return findings


class AndroidSecurityAnalyzer:

    def __init__(self):
        self.inspector = APKInspector()
        self.aapt = find_aapt()
        self.manifest = ManifestAnalyzer(self.aapt)
        self.scanner = StaticSecurityScanner()

    def analyze_file(self, apk):
        inventory = self.inspector.inspect(apk)

        result = {
            "file": apk.name,
            "inventory": inventory,
            "manifest": None,
            "static_findings": []
        }

        if not inventory["valid_zip"]:
            return result

        result["manifest"] = self.manifest.analyze(apk)
        result["static_findings"] = self.scanner.scan(apk)

        return result

    def analyze_directory(self, directory):
        directory = Path(directory).resolve()

        if not directory.is_dir():
            raise ValueError("APK directory does not exist.")

        apks = sorted(directory.glob("*.apk"))

        if not apks:
            raise ValueError("No APK files found.")

        results = [
            self.analyze_file(apk)
            for apk in apks
        ]

        all_findings = []

        for item in results:
            if item["manifest"]:
                all_findings.extend(item["manifest"]["findings"])

            all_findings.extend(item["static_findings"])

        return {
            "tool": "NASA Android Security Analyzer",
            "version": VERSION,
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "scope": "Static APK analysis only",
            "aapt_available": bool(self.aapt),
            "apk_count": len(results),
            "files": results,
            "findings": all_findings,
            "limitations": [
                "Static indicators do not prove exploitability.",
                "Server-side API authorization cannot be established from APK alone.",
                "HTTP session lifecycle requires authorized runtime verification.",
                "DEX string matching may produce false positives.",
                "Split APK files are analyzed individually."
            ]
        }


def write_reports(report, output):
    output.mkdir(parents=True, exist_ok=True)

    json_path = output / "security_report.json"
    html_path = output / "security_report.html"

    json_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    rows = []

    for finding in report["findings"]:
        rows.append(
            "<tr>"
            f"<td>{html.escape(finding['id'])}</td>"
            f"<td>{html.escape(finding['severity'])}</td>"
            f"<td>{html.escape(finding['confidence'])}</td>"
            f"<td>{html.escape(finding['title'])}</td>"
            f"<td>{html.escape(finding.get('recommendation', ''))}</td>"
            "</tr>"
        )

    document = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>NASA Android Security Report</title>
<style>
body{font-family:Arial,sans-serif;margin:32px;background:#f5f6fa;color:#222}
table{border-collapse:collapse;width:100%;background:white}
th,td{border:1px solid #ddd;padding:10px;text-align:left}
th{background:#26364a;color:white}
h1{color:#26364a}
</style>
</head>
<body>
<h1>NASA Android Security Report</h1>
<p>Static APK analysis. Findings require manual or authorized runtime verification.</p>
<table>
<tr><th>ID</th><th>Severity</th><th>Confidence</th><th>Finding</th><th>Recommendation</th></tr>
""" + "\n".join(rows) + """
</table>
</body>
</html>
"""

    html_path.write_text(document, encoding="utf-8")

    return json_path, html_path


def main():
    parser = argparse.ArgumentParser(
        description="NASA Android Security Analyzer"
    )

    parser.add_argument(
        "--input",
        required=True,
        help="Directory containing APK files"
    )

    parser.add_argument(
        "--output",
        default="workspace/android_audits/report",
        help="Output directory"
    )

    args = parser.parse_args()

    analyzer = AndroidSecurityAnalyzer()
    report = analyzer.analyze_directory(args.input)

    output = Path(args.output).resolve()
    json_path, html_path = write_reports(report, output)

    print("\nNASA ANDROID SECURITY ANALYZER")
    print("=" * 42)
    print("APK COUNT:", report["apk_count"])
    print("AAPT AVAILABLE:", report["aapt_available"])
    print("FINDINGS:", len(report["findings"]))
    print("JSON:", json_path)
    print("HTML:", html_path)
    print("\nANALYSIS COMPLETE")


if __name__ == "__main__":
    main()