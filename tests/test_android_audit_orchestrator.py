import json
import tempfile
import unittest
from pathlib import Path

from android.audit_orchestrator import (
    REPORT_NAMES,
    build_summary,
    collect_report,
    create_html,
    deduplicate,
    extract_findings,
    load_json,
    locate_report,
    normalize_findings,
    run_audit,
)


class TestOrchestratorHelpers(unittest.TestCase):

    def test_load_json_valid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "valid.json"
            path.write_text('{"status":"ok"}', encoding="utf-8")
            self.assertEqual(load_json(path), {"status": "ok"})

    def test_load_json_utf8_bom(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bom.json"
            path.write_text(
                '\ufeff{"status":"ok"}',
                encoding="utf-8"
            )
            self.assertEqual(load_json(path), {"status": "ok"})

    def test_load_json_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.json"
            path.write_text("{invalid", encoding="utf-8")
            self.assertIsNone(load_json(path))

    def test_load_json_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "missing.json"
            self.assertIsNone(load_json(path))

    def test_locate_report_nested(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "report" / "nested.json"
            target.parent.mkdir()
            target.write_text("{}", encoding="utf-8")

            self.assertEqual(
                locate_report(root, "nested.json"),
                target
            )

    def test_extract_root_and_nested_findings(self):
        data = {
            "findings": [{"id": "ROOT"}],
            "files": [
                {"findings": [{"id": "NESTED"}]},
                {"findings": ["invalid", {"id": "NESTED2"}]},
            ],
        }

        findings = extract_findings(data)

        self.assertEqual(len(findings), 3)
        self.assertEqual(
            [item["id"] for item, _ in findings],
            ["ROOT", "NESTED", "NESTED2"]
        )
        self.assertEqual(findings[0][1], "root")
        self.assertEqual(findings[1][1], "files[0]")

    def test_extract_rejects_invalid_root(self):
        self.assertEqual(extract_findings([]), [])
        self.assertEqual(extract_findings(None), [])

    def test_normalize_does_not_copy_evidence(self):
        data = {
            "findings": [{
                "id": "TEST",
                "severity": "high",
                "confidence": "medium",
                "evidence": "SENSITIVE_TEST_VALUE",
                "recommendation": "Review configuration",
                "confirmed_vulnerability": False,
            }]
        }

        result = normalize_findings(data, "apk", "report.json")

        self.assertEqual(len(result), 1)
        self.assertNotIn("evidence", result[0])
        self.assertNotIn(
            "SENSITIVE_TEST_VALUE",
            json.dumps(result)
        )
        self.assertEqual(result[0]["severity"], "HIGH")
        self.assertEqual(result[0]["confidence"], "MEDIUM")

    def test_collect_missing_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = collect_report(tmp, "apk", "missing.json")

            self.assertEqual(result["status"], "MISSING")
            self.assertEqual(result["findings"], [])

    def test_collect_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "broken.json"
            path.write_text("{broken", encoding="utf-8")

            result = collect_report(root, "apk", "broken.json")

            self.assertEqual(result["status"], "INVALID_JSON")
            self.assertEqual(result["findings"], [])

    def test_collect_available_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "report.json"
            path.write_text(
                json.dumps({
                    "version": "test",
                    "findings": [{"id": "TEST"}]
                }),
                encoding="utf-8"
            )

            result = collect_report(root, "apk", "report.json")

            self.assertEqual(result["status"], "AVAILABLE")
            self.assertEqual(result["source_version"], "test")
            self.assertEqual(len(result["findings"]), 1)


class TestOrchestratorAggregation(unittest.TestCase):

    @staticmethod
    def finding(module, finding_id, component=None, route=None,
                line=None, recommendation="Review"):
        return {
            "module": module,
            "id": finding_id,
            "severity": "HIGH",
            "confidence": "MEDIUM",
            "component": component,
            "route": route,
            "line": line,
            "impact": "",
            "recommendation": recommendation,
            "confirmed_vulnerability": False,
        }

    def test_deduplicate_exact_duplicates(self):
        first = self.finding("apk", "A")
        second = dict(first)

        result = deduplicate([first, second])

        self.assertEqual(len(result), 1)

    def test_deduplicate_keeps_different_components(self):
        first = self.finding("components", "A", component="ActivityA")
        second = self.finding("components", "A", component="ActivityB")

        result = deduplicate([first, second])

        self.assertEqual(len(result), 2)

    def test_deduplicate_keeps_different_routes(self):
        first = self.finding("deep_links", "A", route="/route-a")
        second = self.finding("deep_links", "A", route="/route-b")

        result = deduplicate([first, second])

        self.assertEqual(len(result), 2)

    def test_summary_counts_only_explicit_true(self):
        items = [
            self.finding("apk", "A"),
            self.finding("apk", "B"),
            self.finding("network", "C"),
        ]
        items[1]["confirmed_vulnerability"] = True
        items[2]["confirmed_vulnerability"] = 1

        summary = build_summary(items)

        self.assertEqual(summary["finding_count"], 3)
        self.assertEqual(summary["confirmed_vulnerability_count"], 1)
        self.assertEqual(summary["indicator_count"], 2)
        self.assertEqual(summary["module_counts"]["apk"], 2)

    def test_html_escapes_untrusted_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "report.html"

            report = {
                "generated_at": "2026-12-25",
                "summary": {"finding_count": 1},
                "modules": [{
                    "module": "<script>alert(1)</script>",
                    "status": "AVAILABLE",
                    "report": "test.json",
                }],
                "findings": [{
                    "module": "<script>alert(1)</script>",
                    "id": "<img src=x>",
                    "severity": "HIGH",
                    "confidence": "HIGH",
                    "component": "<script>",
                    "route": None,
                    "confirmed_vulnerability": False,
                }],
            }

            create_html(report, output)
            content = output.read_text(encoding="utf-8")

            self.assertNotIn("<script>alert(1)</script>", content)
            self.assertNotIn("<img src=x>", content)
            self.assertIn("&lt;script&gt;", content)


class TestOrchestratorIntegration(unittest.TestCase):

    def test_full_audit_with_five_report_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "reports"
            output = Path(tmp) / "output"
            root.mkdir()

            for module, filename in REPORT_NAMES.items():
                path = root / module / filename
                path.parent.mkdir(parents=True)

                if module == "network":
                    data = {
                        "version": "test",
                        "files": [{
                            "findings": [{
                                "id": "NETWORK_TEST",
                                "severity": "INFO",
                                "confidence": "LOW",
                                "recommendation": "Review",
                            }]
                        }]
                    }
                else:
                    data = {
                        "version": "test",
                        "findings": [{
                            "id": module.upper() + "_TEST",
                            "severity": "INFO",
                            "confidence": "LOW",
                            "recommendation": "Review",
                        }]
                    }

                path.write_text(
                    json.dumps(data),
                    encoding="utf-8"
                )

            report, json_path, html_path = run_audit(root, output)

            self.assertEqual(len(report["modules"]), 5)
            self.assertTrue(
                all(item["status"] == "AVAILABLE"
                    for item in report["modules"])
            )
            self.assertEqual(report["summary"]["finding_count"], 5)
            self.assertTrue(json_path.is_file())
            self.assertTrue(html_path.is_file())

            saved = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["summary"]["finding_count"], 5)

    def test_missing_and_invalid_reports_are_not_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "reports"
            output = Path(tmp) / "output"
            root.mkdir()

            apk_path = root / REPORT_NAMES["apk"]
            apk_path.write_text("{invalid", encoding="utf-8")

            report, _, _ = run_audit(root, output)

            statuses = {
                item["module"]: item["status"]
                for item in report["modules"]
            }

            self.assertEqual(statuses["apk"], "INVALID_JSON")
            self.assertEqual(statuses["components"], "MISSING")
            self.assertEqual(
                report["summary"]["finding_count"],
                0
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)