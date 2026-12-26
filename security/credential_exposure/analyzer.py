from __future__ import annotations

import os
import hashlib
import re
import stat
from pathlib import Path
from typing import Iterable


PATTERNS = {
    "PASSWORD_FIELD": re.compile(
        r"""(?i)(?:password|passwd|pwd)\s*['"]?\s*[:=]\s*['"]?([^\s'"&,}]{3,})"""
    ),
    "ACCESS_TOKEN_FIELD": re.compile(
        r"""(?i)(?:access[_-]?token|auth[_-]?token|bearer)\s*['"]?\s*[:=]\s*['"]?([^\s'"&,}]{8,})"""
    ),
    "REFRESH_TOKEN_FIELD": re.compile(
        r"""(?i)refresh[_-]?token\s*['"]?\s*[:=]\s*['"]?([^\s'"&,}]{8,})"""
    ),
    "API_KEY_FIELD": re.compile(
        r"""(?i)(?:api[_-]?key|client[_-]?secret)\s*['"]?\s*[:=]\s*['"]?([^\s'"&,}]{8,})"""
    ),
    "EMAIL_FIELD": re.compile(
        r"""(?i)(?:email|username|login)\s*['"]?\s*[:=]\s*['"]?([^\s'"&,}]{3,})"""
    ),
    "AUTH_HEADER": re.compile(
        r"""(?i)authorization\s*:\s*(?:bearer|basic)\s+([^\s]+)"""
    ),
}

SENSITIVE_CONTEXT = re.compile(
    r"(?i)(login|credential|password|token|authorization|session|account|user.?id)"
)

TEXT_SUFFIXES = {
    ".txt", ".json", ".xml", ".yaml", ".yml", ".ini", ".cfg",
    ".conf", ".properties", ".log", ".http", ".har", ".js",
    ".java", ".kt", ".py", ".smali", ".html", ".md"
}

REDACTED = "[REDACTED]"

PLACEHOLDERS = {
    "null", "none", "changeme", "example", "your_token"
}

DEFAULT_MAX_FILE_BYTES = 2_000_000
DEFAULT_MAX_FILES = 10_000
DEFAULT_MAX_TOTAL_BYTES = 100 * 1024 * 1024
DEFAULT_MAX_FINDINGS = 10_000


def _validate_limit(name: str, value: int) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or value <= 0
    ):
        raise ValueError(
            "{} must be a positive integer".format(name)
        )


def _mask(value: str) -> str:
    """Never disclose any part of the captured value."""
    return REDACTED


def scan_text(
    text: str,
    source: str = "<memory>",
    max_findings: int | None = None
) -> list[dict]:
    if max_findings is not None:
        _validate_limit("max_findings", max_findings)

    findings = []

    for line_no, line in enumerate(text.splitlines(), 1):
        for kind, pattern in PATTERNS.items():
            for match in pattern.finditer(line):
                value = match.group(1).strip().strip('"\'')
                if not value or value.lower() in PLACEHOLDERS:
                    continue

                findings.append({
                    "type": kind,
                    "source": source,
                    "line": line_no,
                    "confidence": "medium" if kind == "EMAIL_FIELD" else "high",
                    "masked_preview": _mask(value),
                    "secret_value_saved": False,
                    "context_sensitive": bool(SENSITIVE_CONTEXT.search(line)),
                })

                if (
                    max_findings is not None
                    and len(findings) >= max_findings
                ):
                    return findings

    return findings


def _iter_candidates(path: Path, skipped: list[dict]):
    try:
        if path.is_symlink():
            skipped.append({
                "path": path.name,
                "reason": "symlink_not_allowed"
            })
            return

        if path.is_file():
            yield path
            return
    except OSError as exc:
        skipped.append({
            "path": path.name,
            "reason": type(exc).__name__
        })
        return

    root_real = os.path.realpath(str(path))
    root_key = os.path.normcase(root_real)

    def onerror(exc):
        error_path = getattr(exc, "filename", None)
        skipped.append({
            "path": Path(error_path).name if error_path else path.name,
            "reason": type(exc).__name__
        })

    for root, directories, filenames in os.walk(
        str(path),
        topdown=True,
        followlinks=False,
        onerror=onerror
    ):
        for filename in filenames:
            candidate = Path(root) / filename

            try:
                if candidate.is_symlink():
                    skipped.append({
                        "path": candidate.name,
                        "reason": "symlink_not_allowed"
                    })
                    continue

                if candidate.is_file():
                    candidate_real = os.path.realpath(str(candidate))
                    candidate_key = os.path.normcase(candidate_real)

                    try:
                        common_path = os.path.commonpath(
                            [root_key, candidate_key]
                        )
                    except ValueError:
                        common_path = ""

                    if os.path.normcase(common_path) != root_key:
                        skipped.append({
                            "path": candidate.name,
                            "reason": "outside_scan_root"
                        })
                        continue

                    yield candidate

            except OSError as exc:
                skipped.append({
                    "path": candidate.name,
                    "reason": type(exc).__name__
                })


def scan_paths(
    paths: Iterable[str],
    max_file_bytes: int = DEFAULT_MAX_FILE_BYTES,
    max_files: int = DEFAULT_MAX_FILES,
    max_total_bytes: int = DEFAULT_MAX_TOTAL_BYTES,
    max_findings: int = DEFAULT_MAX_FINDINGS
) -> dict:
    _validate_limit("max_file_bytes", max_file_bytes)
    _validate_limit("max_files", max_files)
    _validate_limit("max_total_bytes", max_total_bytes)
    _validate_limit("max_findings", max_findings)

    findings = []
    scanned = []
    skipped = []
    seen_files = set()
    source_occurrences = {}

    files_considered = 0
    bytes_read = 0
    limits_reached = []

    stop_scan = False

    def mark_limit(name):
        if name not in limits_reached:
            limits_reached.append(name)

    for raw in paths:
        if stop_scan:
            break

        path = Path(raw)

        if not path.exists():
            skipped.append({
                "path": path.name,
                "reason": "not_found"
            })
            continue

        try:
            candidates = _iter_candidates(path, skipped)

            for file in candidates:
                try:
                    real_path = os.path.realpath(str(file))
                    file_key = os.path.normcase(real_path)
                except (OSError, RuntimeError):
                    file_key = os.path.normcase(os.path.abspath(str(file)))

                if file_key in seen_files:
                    continue

                seen_files.add(file_key)

                if files_considered >= max_files:
                    skipped.append({
                        "path": file.name,
                        "reason": "max_files_limit"
                    })
                    mark_limit("max_files")
                    stop_scan = True
                    break

                files_considered += 1

                if file.suffix.lower() not in TEXT_SUFFIXES:
                    skipped.append({
                        "path": file.name,
                        "reason": "unsupported_or_binary"
                    })
                    continue

                remaining_bytes = max_total_bytes - bytes_read

                if remaining_bytes <= 0:
                    mark_limit("max_total_bytes")
                    stop_scan = True
                    break

                try:
                    pre_open_stat = file.lstat()

                    if stat.S_ISLNK(pre_open_stat.st_mode):
                        skipped.append({
                            "path": file.name,
                            "reason": "symlink_not_allowed"
                        })
                        continue

                    if not stat.S_ISREG(pre_open_stat.st_mode):
                        skipped.append({
                            "path": file.name,
                            "reason": "not_regular_file"
                        })
                        continue

                    with file.open("rb") as handle:
                        opened_stat = os.fstat(handle.fileno())

                        pre_identity = (
                            pre_open_stat.st_dev,
                            pre_open_stat.st_ino
                        )

                        opened_identity = (
                            opened_stat.st_dev,
                            opened_stat.st_ino
                        )

                        if (
                            not pre_open_stat.st_ino
                            or not opened_stat.st_ino
                            or pre_identity != opened_identity
                        ):
                            skipped.append({
                                "path": file.name,
                                "reason": "file_changed_before_open"
                            })
                            continue

                        initial_size = opened_stat.st_size

                        if initial_size > max_file_bytes:
                            skipped.append({
                                "path": file.name,
                                "reason": "file_too_large"
                            })
                            continue

                        if initial_size > remaining_bytes:
                            skipped.append({
                                "path": file.name,
                                "reason": "total_bytes_limit"
                            })
                            mark_limit("max_total_bytes")
                            continue

                        read_limit = min(
                            max_file_bytes,
                            remaining_bytes
                        )

                        raw_content = handle.read(read_limit)

                        bytes_read += len(raw_content)

                        final_size = os.fstat(
                            handle.fileno()
                        ).st_size

                        if final_size > max_file_bytes:
                            skipped.append({
                                "path": file.name,
                                "reason": "file_too_large"
                            })
                            continue

                        if final_size > read_limit:
                            skipped.append({
                                "path": file.name,
                                "reason": "total_bytes_limit"
                                if read_limit == remaining_bytes
                                else "file_too_large"
                            })

                            if read_limit == remaining_bytes:
                                mark_limit("max_total_bytes")

                            continue

                        if final_size != initial_size:
                            skipped.append({
                                "path": file.name,
                                "reason": "file_changed_during_read"
                            })
                            continue

                        if len(raw_content) != initial_size:
                            skipped.append({
                                "path": file.name,
                                "reason": "incomplete_read"
                            })
                            continue

                    content = raw_content.decode(
                        "utf-8",
                        errors="replace"
                    )

                    remaining_findings = (
                        max_findings - len(findings)
                    )

                    if remaining_findings <= 0:
                        mark_limit("max_findings")
                        stop_scan = True
                        break

                    found = scan_text(
                        content,
                        file.name,
                        max_findings=remaining_findings
                    )

                    findings.extend(found)
                    scanned.append(file.name)

                    path_digest = hashlib.sha256(
                        os.fsencode(file_key)
                    ).hexdigest()[:10]

                    source_occurrences.setdefault(
                        file.name, []
                    ).append((found, path_digest))

                    if len(findings) >= max_findings:
                        mark_limit("max_findings")
                        stop_scan = True
                        break

                    if bytes_read >= max_total_bytes:
                        mark_limit("max_total_bytes")
                        stop_scan = True
                        break

                except OSError as exc:
                    skipped.append({
                        "path": file.name,
                        "reason": type(exc).__name__
                    })

        except OSError as exc:
            skipped.append({
                "path": path.name,
                "reason": type(exc).__name__
            })

    for basename, occurrences in source_occurrences.items():
        if len(occurrences) > 1:
            for file_findings, path_digest in occurrences:
                for finding in file_findings:
                    finding["source"] = (
                        "{}#{}".format(basename, path_digest)
                    )

    return {
        "analyzer": "Credential Exposure Analyzer",
        "version": "1.2.0",
        "mode": "local_defensive_scan",
        "files_scanned": len(scanned),
        "files_skipped": len(skipped),
        "finding_count": len(findings),
        "findings": findings,
        "skipped": skipped,
        "bytes_read": bytes_read,
        "files_considered": files_considered,
        "limits": {
            "max_file_bytes": max_file_bytes,
            "max_files": max_files,
            "max_total_bytes": max_total_bytes,
            "max_findings": max_findings
        },
        "limits_reached": limits_reached,
        "limitations": [
            "Pattern matches are indicators, not proof of exposure.",
            "Binary APK files are not decoded by this module.",
            "No network requests are sent.",
            "Captured secret values are not stored.",
            "Previews are fully redacted.",
            "Raw secret fingerprints are not generated.",
            "Scanning stops when an aggregate resource limit is reached."
        ]
    }
