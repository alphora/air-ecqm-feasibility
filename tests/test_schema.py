"""Tests of our report schema (rubric/report.schema.json), exercised via check_report."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from jsonschema import Draft202012Validator  # noqa: E402

from feasibility.report import check_report  # noqa: E402
from helpers import load_schema, make_finding, make_report  # noqa: E402


class SchemaTests(unittest.TestCase):
    def setUp(self):
        self.schema = load_schema()

    def errors(self, report):
        return check_report(report, self.schema, "052")

    def assert_rejected(self, report, path):
        errs = self.errors(report)
        self.assertTrue(errs, "expected errors")
        self.assertTrue(any(e.startswith(path + ":") for e in errs), f"{path} not in {errs}")

    def test_schema_is_valid(self):
        Draft202012Validator.check_schema(self.schema)

    def test_valid_report(self):
        self.assertEqual(self.errors(make_report()), [])

    def test_valid_report_with_finding(self):
        self.assertEqual(self.errors(make_report(findings=[make_finding()])), [])

    def test_invalid_severity(self):
        r = make_report(findings=[make_finding(severity="catastrophic")])
        self.assert_rejected(r, "$.findings[0].severity")

    def test_bad_date(self):
        r = make_report()
        r["environment"]["runDate"] = "2026-13-01"
        self.assert_rejected(r, "$.environment.runDate")

    def test_missing_evidence(self):
        r = make_report(findings=[make_finding(evidence=[])])
        self.assert_rejected(r, "$.findings[0].evidence")

    def test_bool_where_integer_expected(self):
        r = make_report()
        r["source"]["specYear"] = True
        self.assert_rejected(r, "$.source.specYear")

    def test_extra_property(self):
        r = make_report()
        r["bogus"] = 1
        errs = self.errors(r)
        self.assertTrue(any(e.startswith("$:") and "bogus" in e for e in errs), errs)

    def test_bad_finding_id_pattern(self):
        r = make_report(findings=[make_finding(fid="052-C1-01")])
        r["findings"][0]["id"] = "nope"
        self.assert_rejected(r, "$.findings[0].id")

    # jsonschema uses Python re.search, where `$` also matches before a trailing newline.
    # report.ReportValidator overrides `pattern` with ECMA-262 semantics (see ADR-0003).
    def test_measure_number_trailing_newline(self):
        r = make_report()
        r["measure"]["number"] = "052\n"
        self.assert_rejected(r, "$.measure.number")

    def test_finding_id_trailing_newline(self):
        r = make_report(findings=[make_finding("052-C1-01\n")])
        r["findings"][0]["criterion"] = "C1"
        self.assert_rejected(r, "$.findings[0].id")

    def test_to_python_pattern(self):
        from feasibility.report import to_python_pattern

        self.assertEqual(to_python_pattern("^[0-9]{3}$"), r"^[0-9]{3}\Z")
        self.assertEqual(to_python_pattern(r"^\$[0-9]+$"), r"^\$[0-9]+\Z")  # escaped $ kept
        self.assertEqual(to_python_pattern("abc"), "abc")

    def test_errors_sorted_by_path(self):
        r = make_report()
        r["measure"]["number"] = "x"
        r["environment"]["runDate"] = "bad"
        errs = self.errors(r)
        self.assertEqual(errs, sorted(errs))


if __name__ == "__main__":
    unittest.main()
