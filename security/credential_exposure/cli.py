import argparse
import json
import os
import tempfile
import threading
from pathlib import Path

_REPORT_REPLACE_LOCK = threading.Lock()
from .analyzer import (
    DEFAULT_MAX_FILE_BYTES,
    DEFAULT_MAX_FILES,
    DEFAULT_MAX_TOTAL_BYTES,
    DEFAULT_MAX_FINDINGS,
    scan_paths,
)


def _validate_output(output: Path, inputs: list[str]) -> Path:
    output_resolved = output.resolve()

    for raw in inputs:
        source = Path(raw).resolve()

        if output_resolved == source:
            raise ValueError(
                "Output path must not overwrite an input file."
            )

        if source.is_dir():
            try:
                output_resolved.relative_to(source)
            except ValueError:
                pass
            else:
                raise ValueError(
                    "Output report must not be inside an input directory."
                )

    return output_resolved


def _write_report(output: Path, report: dict) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            dir=str(output.parent),
            prefix=".credential-report-",
            suffix=".tmp",
            delete=False
        ) as handle:
            temp_path = Path(handle.name)
            json.dump(report, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())

        with _REPORT_REPLACE_LOCK:
            os.replace(str(temp_path), str(output))

        temp_path = None

    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def main():
    parser = argparse.ArgumentParser(
        description="Local defensive credential exposure scanner"
    )

    parser.add_argument(
        "paths",
        nargs="+",
        help="Local files or directories to inspect"
    )

    parser.add_argument(
        "--out",
        default="credential_exposure_report.json",
        help="Output JSON report path"
    )

    parser.add_argument(
        "--max-file-bytes",
        type=int,
        default=DEFAULT_MAX_FILE_BYTES,
        help="Maximum bytes allowed per file"
    )

    parser.add_argument(
        "--max-files",
        type=int,
        default=DEFAULT_MAX_FILES,
        help="Maximum number of files to consider"
    )

    parser.add_argument(
        "--max-total-bytes",
        type=int,
        default=DEFAULT_MAX_TOTAL_BYTES,
        help="Maximum total bytes to read"
    )

    parser.add_argument(
        "--max-findings",
        type=int,
        default=DEFAULT_MAX_FINDINGS,
        help="Maximum number of findings to return"
    )

    args = parser.parse_args()

    try:
        output = _validate_output(Path(args.out), args.paths)

        report = scan_paths(
            args.paths,
            max_file_bytes=args.max_file_bytes,
            max_files=args.max_files,
            max_total_bytes=args.max_total_bytes,
            max_findings=args.max_findings,
        )

        _write_report(output, report)

    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    print(
        "CREDENTIAL EXPOSURE ANALYZER "
        + str(report["version"])
    )
    print(f"Files scanned: {report['files_scanned']}")
    print(f"Findings: {report['finding_count']}")
    print(f"Report: {output}")
    print("Resource limits:")
    print(f"  Max file bytes: {report['limits']['max_file_bytes']}")
    print(f"  Max files: {report['limits']['max_files']}")
    print(f"  Max total bytes: {report['limits']['max_total_bytes']}")
    print(f"  Max findings: {report['limits']['max_findings']}")
    print("Secret values are not stored in the report.")


if __name__ == "__main__":
    main()
