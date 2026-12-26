import hashlib
import os
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
analyzer = root / "security" / "credential_exposure" / "analyzer.py"
test_file = root / "tests" / "credential_exposure" / "test_qa_1_7.py"

source = analyzer.read_text(encoding="utf-8")

if "import hashlib" not in source:
    source = source.replace(
        "import os\n",
        "import os\nimport hashlib\n",
        1
    )

start = source.find("def scan_paths(")

if start < 0:
    raise RuntimeError("scan_paths() not found")

next_def = re.search(
    r"(?m)^(?:def |class )",
    source[start + 1:]
)

if next_def:
    end = start + 1 + next_def.start()
else:
    end = len(source)

new_function = '''
def scan_paths(
    paths: Iterable[str],
    max_file_bytes: int = 2_000_000
) -> dict:
    if max_file_bytes <= 0:
        raise ValueError("max_file_bytes must be greater than zero")

    findings = []
    scanned = []
    skipped = []
    seen_files = set()
    source_occurrences = {}

    for raw in paths:
        path = Path(raw)

        if not path.exists():
            skipped.append({
                "path": path.name,
                "reason": "not_found"
            })
            continue

        try:
            candidates = (
                [path] if path.is_file()
                else [p for p in path.rglob("*") if p.is_file()]
            )
        except OSError as exc:
            skipped.append({
                "path": path.name,
                "reason": type(exc).__name__
            })
            continue

        for file in candidates:
            try:
                real_path = os.path.realpath(str(file))
                file_key = os.path.normcase(real_path)
            except (OSError, RuntimeError):
                file_key = os.path.normcase(os.path.abspath(str(file)))
                real_path = file_key

            if file_key in seen_files:
                continue

            seen_files.add(file_key)

            if file.suffix.lower() not in TEXT_SUFFIXES:
                skipped.append({
                    "path": file.name,
                    "reason": "unsupported_or_binary"
                })
                continue

            try:
                # Open first, then inspect the opened file descriptor.
                with file.open("rb") as handle:
                    initial_size = os.fstat(handle.fileno()).st_size

                    if initial_size > max_file_bytes:
                        skipped.append({
                            "path": file.name,
                            "reason": "file_too_large"
                        })
                        continue

                    # Never read more than the configured limit plus
                    # one byte. This detects growth without unbounded
                    # reads.
                    raw_content = handle.read(max_file_bytes + 1)

                    final_size = os.fstat(handle.fileno()).st_size

                    if (
                        len(raw_content) > max_file_bytes
                        or final_size > max_file_bytes
                    ):
                        skipped.append({
                            "path": file.name,
                            "reason": "file_too_large"
                        })
                        continue

                content = raw_content.decode(
                    "utf-8",
                    errors="replace"
                )

                found = scan_text(content, file.name)
                findings.extend(found)
                scanned.append(file.name)

                path_digest = hashlib.sha256(
                    os.fsencode(file_key)
                ).hexdigest()[:10]

                source_occurrences.setdefault(
                    file.name, []
                ).append((found, path_digest))

            except OSError as exc:
                skipped.append({
                    "path": file.name,
                    "reason": type(exc).__name__
                })

    # Preserve the old basename for unique names.
    # Disambiguate only when different paths share a basename.
    for basename, occurrences in source_occurrences.items():
        if len(occurrences) > 1:
            for file_findings, path_digest in occurrences:
                for finding in file_findings:
                    finding["source"] = (
                        "{}#{}".format(basename, path_digest)
                    )

    return {
        "analyzer": "Credential Exposure Analyzer",
        "version": "1.1.0",
        "mode": "local_defensive_scan",
        "files_scanned": len(scanned),
        "files_skipped": len(skipped),
        "finding_count": len(findings),
        "findings": findings,
        "skipped": skipped,
        "limitations": [
            "Pattern matches are indicators, not proof of exposure.",
            "Binary APK files are not decoded by this module.",
            "No network requests are sent.",
            "Captured secret values are not stored.",
            "Previews are fully redacted.",
            "Raw secret fingerprints are not generated."
        ]
    }
'''

source = source[:start] + new_function.lstrip() + "\n" + source[end:]
analyzer.write_text(source, encoding="utf-8")

# Update the TOCTOU test to mutate the opened file after fstat
# and before the bounded read.
tests = test_file.read_text(encoding="utf-8")

test_start = tests.find(
    "    def test_01_file_growth_between_stat_and_read(self):"
)

if test_start < 0:
    raise RuntimeError("TOCTOU test not found")

test_end_match = re.search(
    r"(?m)^    # -{5,}",
    tests[test_start + 1:]
)

if not test_end_match:
    raise RuntimeError("TOCTOU test boundary not found")

test_end = test_start + 1 + test_end_match.start()

new_test = '''
    def test_01_file_growth_between_stat_and_read(self):
        target = self.root / "changing.txt"
        target.write_text("small", encoding="utf-8")

        original_open = Path.open

        class MutatingReader:
            def __init__(self, handle):
                self.handle = handle
                self.mutated = False

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc_value, traceback):
                self.handle.close()

            def fileno(self):
                return self.handle.fileno()

            def read(self, size=-1):
                if not self.mutated:
                    self.mutated = True
                    target.write_bytes(b"X" * 256)

                return self.handle.read(size)

        def patched_open(path, *args, **kwargs):
            handle = original_open(path, *args, **kwargs)

            if path == target:
                return MutatingReader(handle)

            return handle

        with patch.object(Path, "open", new=patched_open):
            report = scan_paths(
                [str(target)],
                max_file_bytes=64
            )

        self.assertEqual(
            report["files_scanned"],
            0,
            "TOCTOU: oversized file was scanned after growing"
        )

        self.assertTrue(
            any(
                item["path"] == target.name
                and item["reason"] == "file_too_large"
                for item in report["skipped"]
            ),
            "Expected oversized file to be skipped"
        )
'''

tests = tests[:test_start] + new_test + "\n" + tests[test_end:]
test_file.write_text(tests, encoding="utf-8")

print("ANALYZER_PATCHED")
print("TOCTOU_TEST_UPDATED")
