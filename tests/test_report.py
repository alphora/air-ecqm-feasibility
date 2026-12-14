import sys
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility.report import (  # noqa: E402
    SUMMARY_FILENAME,
    check_consistency,
    check_report,
    markdown_path,
    report_folder,
    short_name_slug,
    slugify,
    summary_path,
)
from helpers import load_schema, make_finding, make_no_spec_report, make_report  # noqa: E402


class ConsistencyTests(unittest.TestCase):
    def test_valid(self):
        report = make_report(findings=[make_finding("052-C1-01"), make_finding("052-C2-01")])
        self.assertEqual(check_consistency(report, "052"), [])

    def test_no_stem_skips_name_check(self):
        self.assertEqual(check_consistency(make_report()), [])

    def test_stem_mismatch(self):
        errs = check_consistency(make_report(), "053")
        self.assertEqual(len(errs), 1)
        self.assertIn("'053'", errs[0])
        self.assertIn("'052'", errs[0])

    def test_duplicate_ids(self):
        report = make_report(findings=[make_finding("052-C1-01"), make_finding("052-C1-01")])
        errs = check_consistency(report, "052")
        self.assertEqual(len(errs), 1)
        self.assertIn("duplicate finding id(s): 052-C1-01", errs[0])

    def test_id_must_carry_the_measure_number(self):
        report = make_report(findings=[make_finding("053-C1-01")])
        errs = check_consistency(report, "052")
        self.assertTrue(any("must start with '052-C1-'" in e for e in errs), errs)

    def test_old_id_format_rejected_by_schema(self):
        from feasibility.report import validate
        from helpers import load_schema

        errs = validate(make_report(findings=[make_finding("052-C1-01", id="C1-01")]), load_schema())
        self.assertTrue(any("findings[0].id" in e for e in errs), errs)

    def test_id_prefix_mismatch(self):
        report = make_report(findings=[make_finding("052-C2-01", criterion="C1")])
        errs = check_consistency(report, "052")
        self.assertEqual(len(errs), 1)
        self.assertIn("052-C2-01", errs[0])
        self.assertIn("C1", errs[0])

    def test_no_specification_with_findings(self):
        report = make_no_spec_report(findings=[make_finding()])
        errs = check_consistency(report, "052")
        self.assertEqual(len(errs), 1)
        self.assertIn("no-specification", errs[0])

    def test_no_specification_clean(self):
        self.assertEqual(check_consistency(make_no_spec_report(), "052"), [])

    def test_assessed_with_null_spec_file(self):
        report = make_report()
        report["source"]["specFile"] = None
        errs = check_consistency(report, "052")
        self.assertEqual(len(errs), 1)
        self.assertIn("specFile", errs[0])

    def test_assessed_with_empty_spec_file(self):
        report = make_report()
        report["source"]["specFile"] = ""
        self.assertEqual(len(check_consistency(report, "052")), 1)

    def test_unknown_finding_id_in_data_element(self):
        report = make_report(
            findings=[make_finding("052-C1-01")],
            dataElements=[{"name": "Age", "status": "mapped", "findingIds": ["052-C1-01", "052-C3-09"]}],
        )
        errs = check_consistency(report, "052")
        self.assertEqual(len(errs), 1)
        self.assertIn("052-C3-09", errs[0])
        self.assertIn("Age", errs[0])

    def test_known_finding_id_in_data_element(self):
        report = make_report(
            findings=[make_finding("052-C1-01")],
            dataElements=[{"name": "Age", "status": "mapped", "findingIds": ["052-C1-01"]}],
        )
        self.assertEqual(check_consistency(report, "052"), [])


class CheckReportTests(unittest.TestCase):
    def setUp(self):
        self.schema = load_schema()

    def test_valid(self):
        self.assertEqual(check_report(make_report(), self.schema, "052"), [])

    def test_direct_mapping_needs_no_finding(self):
        # ADR-0014: a direct mapping is recorded only in dataElements, with no finding.
        report = make_report(
            findings=[make_finding("052-C1-01", "moderate")],
            dataElements=[
                {"name": "Spirometry result", "profile": "Observation Clinical Result",
                 "element": "valueQuantity", "status": "mapped"},
                {"name": "COPD symptoms", "profile": "Simple Observation", "element": "code",
                 "status": "mapped", "findingIds": []},
                {"name": "COPD diagnosis", "status": "mapped", "findingIds": ["052-C1-01"]},
            ],
        )
        self.assertEqual(check_report(report, self.schema, "052"), [])

    def test_schema_errors_returned_first(self):
        # Also has a stem mismatch, but only schema errors should be reported.
        report = make_report(findings=[make_finding("052-C1-01", "critical")])
        errs = check_report(report, self.schema, "999")
        self.assertTrue(errs)
        self.assertTrue(all(e.startswith("$") for e in errs), errs)
        self.assertFalse(any("does not match measure number" in e for e in errs))

    def test_consistency_skipped_for_schema_invalid_input(self):
        # Lacks 'measure'; consistency check would KeyError if it ran.
        report = make_report()
        del report["measure"]
        errs = check_report(report, self.schema, "052")
        self.assertIn("$: 'measure' is a required property", errs)

    def test_non_dict_input(self):
        errs = check_report([], self.schema, "052")
        self.assertEqual(len(errs), 1)
        self.assertIn("is not of type 'object'", errs[0])

    def test_consistency_errors_after_schema_passes(self):
        errs = check_report(make_report(), self.schema, "053")
        self.assertEqual(len(errs), 1)
        self.assertIn("does not match", errs[0])


class PathTests(unittest.TestCase):
    # Expected behavior per platform:
    #
    # | Platform         | Input                                  | markdown_path                    | summary_path                     |
    # | ---------------- | -------------------------------------- | -------------------------------- | -------------------------------- |
    # | macOS/Linux      | /home/u/repo/reports/052.json          | /home/u/repo/reports/052.md      | /home/u/repo/reports/summary.csv |
    # | Windows backslash| C:\Users\u\repo\reports\052.json       | C:\Users\u\repo\reports\052.md   | C:\Users\u\repo\reports\summary.csv |
    # | Windows forward  | C:/Users/u/repo/reports/052.json       | C:\Users\u\repo\reports\052.md   | C:\Users\u\repo\reports\summary.csv |
    #
    # (PureWindowsPath normalizes forward slashes to backslashes; compared structurally.)

    def test_posix(self):
        p = PurePosixPath("/home/u/repo/reports/052.json")
        md = markdown_path(p)
        self.assertEqual(md, PurePosixPath("/home/u/repo/reports/052.md"))
        self.assertEqual(md.parent, p.parent)
        self.assertEqual(summary_path(p.parent), PurePosixPath("/home/u/repo/reports/summary.csv"))

    def test_windows_backslash(self):
        p = PureWindowsPath(r"C:\Users\u\repo\reports\052.json")
        md = markdown_path(p)
        self.assertEqual(md, PureWindowsPath(r"C:\Users\u\repo\reports\052.md"))
        self.assertEqual(md.parent, p.parent)
        self.assertEqual(summary_path(p.parent), PureWindowsPath(r"C:\Users\u\repo\reports\summary.csv"))

    def test_windows_forward_slash(self):
        p = PureWindowsPath("C:/Users/u/repo/reports/052.json")
        md = markdown_path(p)
        self.assertEqual(md, PureWindowsPath(r"C:\Users\u\repo\reports\052.md"))
        self.assertEqual(md, PureWindowsPath("C:/Users/u/repo/reports/052.md"))
        self.assertEqual(md.parent, p.parent)
        self.assertEqual(summary_path(p.parent), PureWindowsPath("C:/Users/u/repo/reports/summary.csv"))

    def test_summary_name(self):
        self.assertEqual(SUMMARY_FILENAME, "summary.csv")
        self.assertEqual(summary_path(PurePosixPath("/x")).name, "summary.csv")

    def test_markdown_suffix_only_replaced(self):
        self.assertEqual(markdown_path(PurePosixPath("/a/b.c/052.json")).name, "052.md")


class FolderNameTests(unittest.TestCase):
    def report(self, **measure):
        return {"measure": {"number": "052", "title": "Chronic Obstructive Pulmonary Disease (COPD): Spirometry", **measure}}

    def test_slugify(self):
        cases = {
            "COPD Spirometry": "copd-spirometry",
            "  OSA: Therapy / Adherence!! ": "osa-therapy-adherence",
            "PAM Gains (12 months)": "pam-gains-12-months",
            "Ünïcode café": "n-code-caf",
            "": "",
        }
        for text, expected in cases.items():
            with self.subTest(text=text):
                self.assertEqual(slugify(text), expected)

    def test_slugify_cuts_at_word_boundary(self):
        out = slugify("alpha beta gamma delta epsilon zeta eta theta iota", max_len=20)
        self.assertEqual(out, "alpha-beta-gamma")
        self.assertLessEqual(len(out), 20)
        self.assertEqual(slugify("x" * 50, max_len=10), "x" * 10)

    def test_short_name_preferred(self):
        self.assertEqual(short_name_slug(self.report(shortName="COPD Spirometry")), "copd-spirometry")

    def test_title_fallback_uses_first_four_words(self):
        self.assertEqual(short_name_slug(self.report()), "chronic-obstructive-pulmonary-disease")

    def test_empty_names_fall_back_to_measure(self):
        self.assertEqual(short_name_slug(self.report(title="", shortName="!!!")), "measure")

    # | Platform          | reports_dir                 | report_folder                               |
    # | ----------------- | --------------------------- | ------------------------------------------- |
    # | macOS/Linux       | /home/u/repo/reports        | /home/u/repo/reports/052-copd-spirometry    |
    # | Windows backslash | C:\Users\u\repo\reports       | C:\Users\u\repo\reports\052-copd-spirometry  |
    # | Windows forward   | C:/Users/u/repo/reports     | C:\Users\u\repo\reports\052-copd-spirometry  |
    def test_report_folder_posix(self):
        got = report_folder(PurePosixPath("/home/u/repo/reports"), self.report(shortName="COPD Spirometry"))
        self.assertEqual(got, PurePosixPath("/home/u/repo/reports/052-copd-spirometry"))

    def test_report_folder_windows_backslash(self):
        got = report_folder(PureWindowsPath(r"C:\Users\u\repo\reports"), self.report(shortName="COPD Spirometry"))
        self.assertEqual(got, PureWindowsPath(r"C:\Users\u\repo\reports\052-copd-spirometry"))

    def test_report_folder_windows_forward_slash(self):
        got = report_folder(PureWindowsPath("C:/Users/u/repo/reports"), self.report(shortName="COPD Spirometry"))
        self.assertEqual(got, PureWindowsPath(r"C:\Users\u\repo\reports\052-copd-spirometry"))
        self.assertEqual(got.name, "052-copd-spirometry")


if __name__ == "__main__":
    unittest.main()
