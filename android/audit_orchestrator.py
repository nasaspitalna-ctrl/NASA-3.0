import argparse
import html
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


VERSION = "1.0.2"

REPORT_NAMES = {
    "apk": "security_report.json",
    "components": "component_security_report.json",
    "deep_links": "deep_link_report.json",
    "runtime": "runtime_security_report.json",
    "network": "network_security_report.json",
}


def load_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None


def locate_report(root, filename):
    root = Path(root)
    candidates = sorted(
        root.rglob(filename),
        key=lambda p: (len(p.parts), str(p).lower())
    )
    return candidates[0] if candidates else None


def extract_findings(data):
    if not isinstance(data, dict):
        return []

    result = []

    root_findings = data.get("findings")
    if isinstance(root_findings, list):
        result.extend(
            (item, "root")
            for item in root_findings
            if isinstance(item, dict)
        )

    nested_files = data.get("files")
    if isinstance(nested_files, list):
        for file_index, file_item in enumerate(nested_files):
            if not isinstance(file_item, dict):
                continue

            nested = file_item.get("findings")
            if isinstance(nested, list):
                result.extend(
                    (item, f"files[{file_index}]")
                    for item in nested
                    if isinstance(item, dict)
                )

    return result


def normalize_findings(data, module, source_name):
    normalized = []

    for index, (item, location) in enumerate(extract_findings(data)):
        normalized.append({
            "module": module,
            "source_report": source_name,
            "source_location": location,
            "source_index": index,
            "id": str(item.get("id", "UNKNOWN")),
            "severity": str(item.get("severity", "INFO")).upper(),
            "confidence": str(item.get("confidence", "LOW")).upper(),
            "component": item.get("component"),
            "route": item.get("route"),
            "line": item.get("line"),
            "impact": str(item.get("impact", "")),
            "recommendation": str(item.get("recommendation", "")),
            "confirmed_vulnerability": (
                item.get("confirmed_vulnerability") is True
            ),
        })

    return normalized


def collect_report(root, module, filename):
    path = locate_report(root, filename)

    if path is None:
        return {
            "module": module,
            "status": "MISSING",
            "report": filename,
            "findings": [],
        }

    data = load_json(path)

    if not isinstance(data, dict):
        return {
            "module": module,
            "status": "INVALID_JSON",
            "report": str(path.relative_to(root)),
            "findings": [],
        }

    relative_path = str(path.relative_to(root))

    return {
        "module": module,
        "status": "AVAILABLE",
        "report": relative_path,
        "source_version": data.get("version", "unknown"),
        "findings": normalize_findings(data, module, relative_path),
    }


def deduplicate(findings):
    unique = {}

    for item in findings:
        key = (
            item["module"],
            item["id"],
            item["component"],
            item["route"],
            item["line"],
            item["recommendation"],
        )
        unique[key] = item

    return list(unique.values())


def build_summary(findings):
    severities = Counter()
    modules = Counter()
    confirmed = 0

    for item in findings:
        severities[item["severity"]] += 1
        modules[item["module"]] += 1

        if item["confirmed_vulnerability"] is True:
            confirmed += 1

    return {
        "finding_count": len(findings),
        "confirmed_vulnerability_count": confirmed,
        "indicator_count": len(findings) - confirmed,
        "severity_counts": dict(severities),
        "module_counts": dict(modules),
    }


def create_html(report, output):
    rows = []

    for item in report["findings"]:
        values = [
            item["module"],
            item["id"],
            item["severity"],
            item["confidence"],
            str(item["component"] or item["route"] or ""),
            "Yes" if item["confirmed_vulnerability"] else "No",
        ]
        cells = "".join(
            "<td>" + html.escape(str(value)) + "</td>"
            for value in values
        )
        rows.append("<tr>" + cells + "</tr>")

    statuses = "".join(
        "<li>" + html.escape(
            f"{item['module']}: {item['status']} ({item['report']})"
        ) + "</li>"
        for item in report["modules"]
    )

    summary = html.escape(
        json.dumps(report["summary"], ensure_ascii=False, indent=2)
    )

    document = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>NASA Android Audit Report</title>
<style>
body{font-family:Arial,sans-serif;margin:32px;color:#222}
table{border-collapse:collapse;width:100%;margin-top:20px}
th,td{border:1px solid #ccc;padding:8px;text-align:left}
th{background:#eee}
.note{padding:12px;background:#f4f4f4}
</style>
</head>
<body>
<h1>NASA Android Audit Report</h1>
<p>Generated: """ + html.escape(report["generated_at"]) + """</p>
<div class="note">
<p>Static and log indicators are not automatically confirmed vulnerabilities.</p>
<p>Missing or invalid reports are not interpreted as clean results.</p>
</div>
<h2>Summary</h2>
<pre>""" + summary + """</pre>
<h2>Module status</h2>
<ul>""" + statuses + """</ul>
<h2>Findings</h2>
<table>
<tr><th>Module</th><th>Finding</th><th>Severity</th>
<th>Confidence</th><th>Component / route</th><th>Confirmed</th></tr>
""" + "".join(rows) + """
</table>
</body>
</html>
"""

    output.write_text(document, encoding="utf-8")


def run_audit(report_dir, output_dir):
    report_dir = Path(report_dir).resolve()
    output_dir = Path(output_dir).resolve()

    if not report_dir.is_dir():
        raise FileNotFoundError("Reports directory does not exist.")

    output_dir.mkdir(parents=True, exist_ok=True)

    module_reports = [
        collect_report(report_dir, module, filename)
        for module, filename in REPORT_NAMES.items()
    ]

    all_findings = []

    for item in module_reports:
        all_findings.extend(item["findings"])

    unique_findings = deduplicate(all_findings)

    report = {
        "analyzer": "NASA Android Audit Orchestrator",
        "version": VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "Aggregation of existing local JSON reports only.",
        "modules": module_reports,
        "summary": build_summary(unique_findings),
        "findings": unique_findings,
        "limitations": [
            "The orchestrator aggregates existing reports; it does not rerun analyzers.",
            "Missing and invalid reports are not interpreted as passing results.",
            "Static indicators do not independently prove vulnerabilities.",
            "Only explicit source confirmation is counted as confirmed.",
            "Some source report schemas may require future adapters.",
            "Sensitive source evidence is intentionally not copied into the aggregate report."
        ],
    }

    json_path = output_dir / "android_audit_report.json"
    html_path = output_dir / "android_audit_report.html"

    json_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    create_html(report, html_path)

    return report, json_path, html_path


def main():
    parser = argparse.ArgumentParser(
        description="NASA Android Audit Orchestrator"
    )
    parser.add_argument("--reports", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    report, json_path, html_path = run_audit(
        args.reports,
        args.output
    )

    print("NASA ANDROID AUDIT ORCHESTRATOR", VERSION)
    print("MODULES:", len(report["modules"]))
    print("AVAILABLE:", sum(x["status"] == "AVAILABLE" for x in report["modules"]))
    print("MISSING:", sum(x["status"] == "MISSING" for x in report["modules"]))
    print("INVALID:", sum(x["status"] == "INVALID_JSON" for x in report["modules"]))
    print("FINDINGS:", report["summary"]["finding_count"])
    print("CONFIRMED:", report["summary"]["confirmed_vulnerability_count"])
    print("INDICATORS:", report["summary"]["indicator_count"])
    print("JSON:", json_path)
    print("HTML:", html_path)
    print("AUDIT COMPLETE")


if __name__ == "__main__":
    main()