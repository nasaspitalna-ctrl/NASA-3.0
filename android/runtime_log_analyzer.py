import json
import re
from pathlib import Path
from collections import Counter


ROOT = Path(__file__).resolve().parent.parent
AUDIT = ROOT / "workspace" / "android_audits" / "GlovoRider"

INPUT = AUDIT / "runtime_log.txt"
OUTPUT = AUDIT / "runtime_security_report.json"

RULES = [
    {
        "id": "APP_CRASH",
        "pattern": r"FATAL EXCEPTION|Process .* has died",
        "severity": "HIGH",
        "confidence": "HIGH",
        "impact": "Application process may terminate unexpectedly.",
        "recommendation": "Investigate the exception and fix the underlying application error."
    },
    {
        "id": "JAVA_EXCEPTION",
        "pattern": r"\b(?:Exception|Error):",
        "severity": "MEDIUM",
        "confidence": "MEDIUM",
        "impact": "An application or runtime exception was logged.",
        "recommendation": "Review the stack trace and determine whether the error affects security or availability."
    },
    {
        "id": "TLS_CERTIFICATE_ERROR",
        "pattern": r"SSLHandshakeException|CertPathValidatorException|CERTIFICATE_VERIFY_FAILED",
        "severity": "MEDIUM",
        "confidence": "HIGH",
        "impact": "A TLS certificate validation or handshake problem occurred.",
        "recommendation": "Review certificate configuration and ensure normal certificate validation remains enabled."
    },
    {
        "id": "CLEARtext_HTTP",
        "pattern": r"http://[A-Za-z0-9.-]+",
        "severity": "REVIEW",
        "confidence": "LOW",
        "impact": "A cleartext HTTP URL appears in the log. It does not prove that sensitive traffic uses HTTP.",
        "recommendation": "Identify the URL owner and verify that sensitive communications use HTTPS."
    },
    {
        "id": "WEBVIEW_DEBUG",
        "pattern": r"setWebContentsDebuggingEnabled|WebView.*debug",
        "severity": "REVIEW",
        "confidence": "LOW",
        "impact": "A WebView debugging indicator appears in the log.",
        "recommendation": "Verify the production WebView configuration in application code."
    },
    {
        "id": "TOKEN_OR_SESSION_INDICATOR",
        "pattern": r"(?i)\b(access_token|refresh_token|session_id|authorization|bearer)\b",
        "severity": "HIGH",
        "confidence": "MEDIUM",
        "impact": "A potentially sensitive authentication field is mentioned in a log line.",
        "recommendation": "Check whether a real credential value was logged. Remove sensitive logging and rotate exposed test credentials if necessary."
    },
    {
        "id": "COOKIE_INDICATOR",
        "pattern": r"(?i)\b(set-cookie|cookie)\s*[:=]",
        "severity": "HIGH",
        "confidence": "MEDIUM",
        "impact": "A cookie-related field may have been logged.",
        "recommendation": "Prevent cookie values from entering logs. Review logging and diagnostic configuration."
    },
    {
        "id": "PASSWORD_INDICATOR",
        "pattern": r"(?i)\b(password|passwd|client_secret|api_key)\s*[:=]",
        "severity": "HIGH",
        "confidence": "MEDIUM",
        "impact": "A potentially sensitive field may have entered diagnostic output.",
        "recommendation": "Remove secret values from logs and use secure secret storage."
    },
]

SECRET_PATTERNS = [
    re.compile(r"(?i)(authorization\s*[:=]\s*)([^\s,;]+)"),
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/-]+=*"),
    re.compile(r"(?i)((?:access_token|refresh_token|session_id|password|passwd|client_secret|api_key)\s*[=:]\s*)[^\s&;,]+"),
    re.compile(r"(?i)((?:set-cookie|cookie)\s*[:=]\s*)[^\r\n]+"),
    re.compile(r"(?i)(https?://[^?\s]+)\?[^\s]+"),
]


def redact(text):
    result = text

    for pattern in SECRET_PATTERNS:
        result = pattern.sub(r"\1[REDACTED]", result)

    result = re.sub(
        r"(?i)\b[A-Za-z0-9_-]*(?:token|secret|password|session)[A-Za-z0-9_-]*\b",
        "[SENSITIVE_FIELD]",
        result
    )

    return result[:500]


def analyze():
    if not INPUT.exists():
        raise FileNotFoundError(f"Log file not found: {INPUT}")

    findings = []
    counts = Counter()
    total_lines = 0

    with INPUT.open("r", encoding="utf-8-sig", errors="replace") as stream:
        for line_number, line in enumerate(stream, 1):
            total_lines = line_number

            for rule in RULES:
                if re.search(rule["pattern"], line):
                    counts[rule["id"]] += 1

                    findings.append({
                        "id": rule["id"],
                        "severity": rule["severity"],
                        "confidence": rule["confidence"],
                        "line": line_number,
                        "evidence": redact(line.strip()),
                        "impact": rule["impact"],
                        "recommendation": rule["recommendation"],
                        "confirmed_vulnerability": False
                    })

    report = {
        "analyzer": "NASA Runtime Log Analyzer",
        "version": "1.0.1",
        "input_file": INPUT.name,
        "analysis_mode": "LOCAL_STATIC_LOG_ANALYSIS",
        "total_lines_analyzed": total_lines,
        "total_findings": len(findings),
        "finding_counts": dict(counts),
        "findings": findings,
        "limitations": [
            "Log indicators do not independently prove a vulnerability.",
            "A logged token field does not prove that a valid token was exposed.",
            "TLS errors do not prove certificate validation is disabled.",
            "HTTP URL presence does not prove sensitive data was transmitted over HTTP.",
            "Dynamic authorization and server-side behavior are not verified."
        ]
    }

    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("NASA RUNTIME LOG ANALYZER 1.0.1")
    print("TOTAL LINES:", total_lines)
    print("FINDINGS:", len(findings))
    print("FINDING COUNTS:", dict(counts))
    print("REPORT:", OUTPUT)
    print("ANALYSIS COMPLETE")

if __name__ == "__main__":
    analyze()