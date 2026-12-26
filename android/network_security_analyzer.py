import argparse
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0"
MAX_FILE_SIZE = 20 * 1024 * 1024

RULES = [
    ("TLS_CERTIFICATE_ERROR", "REVIEW", "MEDIUM",
     r"certificate verify failed|certpath|sslhandshakeexception|certificate_unknown|unable to get local issuer certificate",
     "Review certificate chain and hostname validation."),
    ("TLS_PROTOCOL_ERROR", "REVIEW", "MEDIUM",
     r"sslprotocolException|tls alert|handshake_failure|protocol_version",
     "Review TLS versions and server compatibility."),
    ("HTTP_PLAINTEXT_URL", "REVIEW", "LOW",
     r"http://[^\s\"'<>]+",
     "Check whether the endpoint should use HTTPS and whether sensitive data is transmitted."),
    ("SENSITIVE_URL_PARAMETER", "REVIEW", "MEDIUM",
     r"(?i)(?:[?&]|%3f|%26)(?:access_token|refresh_token|token|session|session_id|auth|authorization|password|passwd|secret|api_key|key)=",
     "Avoid placing credentials or session identifiers in URLs."),
    ("HTTP_REDIRECT", "INFO", "LOW",
     r"(?:HTTP/\d(?:\.\d)?\s+30[1278]\b|response\s+code\s*[:=]\s*30[1278]\b)",
     "Review redirect destination and ensure HTTPS is maintained."),
    ("LOCATION_HEADER", "INFO", "LOW",
     r"(?im)^\s*location\s*:\s*\S+",
     "Review redirect destination for unexpected hosts or protocol downgrade."),
    ("COOKIE_HEADER", "REVIEW", "LOW",
     r"(?im)^\s*(?:set-cookie|cookie)\s*:",
     "Ensure cookie values are not retained in logs; review cookie security attributes."),
    ("AUTHORIZATION_HEADER", "REVIEW", "LOW",
     r"(?im)^\s*authorization\s*:",
     "Redact Authorization values from logs and restrict diagnostic log access."),
]

COMPILED = [
    (name, severity, confidence, re.compile(pattern, re.I), recommendation)
    for name, severity, confidence, pattern, recommendation in RULES
]


def analyze_file(path):
    path = Path(path)
    if path.stat().st_size > MAX_FILE_SIZE:
        return {
            "file": path.name, "status": "SKIPPED",
            "reason": "File exceeds 20 MB limit.",
            "total_lines": 0, "total_findings": 0,
            "finding_counts": {}, "findings": []
        }

    findings = []
    counts = Counter()
    total_lines = 0

    with path.open("r", encoding="utf-8-sig", errors="replace") as stream:
        for line_number, line in enumerate(stream, 1):
            total_lines += 1
            for name, severity, confidence, pattern, recommendation in COMPILED:
                if pattern.search(line):
                    counts[name] += 1
                    findings.append({
                        "id": name,
                        "severity": severity,
                        "confidence": confidence,
                        "line": line_number,
                        "evidence": "Pattern matched; raw line and sensitive values omitted.",
                        "impact": "Indicator observed in local log; not a confirmed vulnerability.",
                        "recommendation": recommendation,
                        "confirmed_vulnerability": False
                    })

    return {
        "file": path.name,
        "status": "ANALYZED",
        "total_lines": total_lines,
        "total_findings": len(findings),
        "finding_counts": dict(counts),
        "findings": findings
    }


def run_analysis(source, output):
    source = Path(source)
    if source.is_file():
        files = [source]
    elif source.is_dir():
        files = sorted(
            p for p in source.rglob("*")
            if p.is_file() and p.suffix.lower() in {".log", ".txt"}
        )
    else:
        raise FileNotFoundError("Input path does not exist.")

    reports = [analyze_file(p) for p in files]
    combined = Counter()
    for item in reports:
        combined.update(item["finding_counts"])

    report = {
        "analyzer": "NASA Network Security Analyzer",
        "version": VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "scope": "Local text logs only; no network connections performed.",
        "files_analyzed": sum(x["status"] == "ANALYZED" for x in reports),
        "files_skipped": sum(x["status"] == "SKIPPED" for x in reports),
        "total_lines_analyzed": sum(x["total_lines"] for x in reports),
        "total_findings": sum(x["total_findings"] for x in reports),
        "finding_counts": dict(combined),
        "files": reports,
        "limitations": [
            "Log indicators do not independently prove a vulnerability.",
            "Raw source lines and sensitive values are not stored.",
            "HTTP URL presence does not prove sensitive data was transmitted over HTTP.",
            "Header names do not prove credential exposure.",
            "TLS errors do not prove certificate validation is disabled.",
            "Dynamic authorization and server-side behavior are not verified."
        ]
    }

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report, output


def main():
    parser = argparse.ArgumentParser(description="NASA Network Security Analyzer")
    parser.add_argument("--input", required=True)
    parser.add_argument("--output")
    args = parser.parse_args()

    source = Path(args.input)
    output = Path(args.output) if args.output else (
        source / "network_security_report.json"
        if source.is_dir()
        else source.parent / "network_security_report.json"
    )

    report, path = run_analysis(source, output)
    print("NASA NETWORK SECURITY ANALYZER", VERSION)
    print("FILES ANALYZED:", report["files_analyzed"])
    print("FILES SKIPPED:", report["files_skipped"])
    print("TOTAL LINES:", report["total_lines_analyzed"])
    print("FINDINGS:", report["total_findings"])
    print("FINDING COUNTS:", report["finding_counts"])
    print("REPORT:", path.resolve())
    print("ANALYSIS COMPLETE")


if __name__ == "__main__":
    main()