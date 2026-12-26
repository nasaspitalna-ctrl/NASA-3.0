import json
from collections import Counter
from pathlib import Path

SENSITIVE_WORDS = (
    "order", "profile", "payment", "session",
    "login", "verification", "applicant",
    "shift", "customerchat", "support"
)


def analyze_report(report_path):
    source = Path(report_path)

    with source.open("r", encoding="utf-8") as file:
        report = json.load(file)

    routes = []
    findings = []

    for component in report.get("components", []):
        name = component.get("name", "")
        filters = component.get("intent_filters", [])

        for index, item in enumerate(filters):
            data = item.get("data", [])

            if isinstance(data, dict):
                data = [data]

            categories = item.get("categories", [])
            category_names = [str(x).lower() for x in categories]

            route = {
                "component": name,
                "component_type": component.get("type"),
                "filter_index": index,
                "actions": item.get("actions", []),
                "categories": categories,
                "data": data,
                "external_entry": (
                    "android.intent.category.browsable"
                    in category_names
                )
            }

            route_text = json.dumps(
                route, ensure_ascii=False
            ).lower()

            if route["external_entry"]:
                findings.append({
                    "id": "BROWSABLE_DEEP_LINK",
                    "severity": "INFO",
                    "confidence": "HIGH",
                    "component": name,
                    "filter_index": index,
                    "evidence": "BROWSABLE category present",
                    "recommendation": (
                        "Review input validation and authorization "
                        "in the corresponding application handler."
                    )
                })

            matched = [
                word for word in SENSITIVE_WORDS
                if word in route_text
            ]

            if matched:
                findings.append({
                    "id": "SENSITIVE_ROUTE_REVIEW",
                    "severity": "REVIEW",
                    "confidence": "LOW",
                    "component": name,
                    "filter_index": index,
                    "matched_terms": matched,
                    "evidence": "Sensitive route-related terms found",
                    "recommendation": (
                        "Review authorization and server-side access "
                        "checks. Route names alone do not prove a flaw."
                    )
                })

            routes.append(route)

    keys = Counter(
        (r["component"], json.dumps(r["data"], sort_keys=True))
        for r in routes
    )

    duplicates = [
        {"component": key[0], "data": key[1], "count": count}
        for key, count in keys.items() if count > 1
    ]

    return {
        "analyzer": "NASA Deep Link Analyzer",
        "version": "1.0",
        "source_report": str(source),
        "route_count": len(routes),
        "finding_count": len(findings),
        "routes": routes,
        "duplicates": duplicates,
        "findings": findings,
        "limitations": [
            "Static manifest analysis only.",
            "Does not inspect runtime behavior.",
            "Does not establish authorization correctness.",
            "Does not prove exploitability.",
            "URI data is limited by the source parser output."
        ]
    }


def main():
    root = Path(__file__).resolve().parent.parent
    audit_dir = (
        root / "workspace" / "android_audits"
        / "GlovoRider" / "report"
    )

    source = audit_dir / "component_security_report.json"
    output = audit_dir / "deep_link_report.json"

    result = analyze_report(source)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("NASA DEEP LINK ANALYZER 1.0")
    print("ROUTES:", result["route_count"])
    print("FINDINGS:", result["finding_count"])
    print("DUPLICATES:", len(result["duplicates"]))
    print("REPORT:", output)
    print("ANALYSIS COMPLETE")


if __name__ == "__main__":
    main()