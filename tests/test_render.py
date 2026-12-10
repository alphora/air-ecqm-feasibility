import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility.render import SUMMARY_COLUMNS, cell, render_markdown, summary_row  # noqa: E402
from feasibility.scoring import SEVERITIES, calculate_scores  # noqa: E402
from helpers import load_scoring_config, make_finding, make_no_spec_report, make_report  # noqa: E402

CONFIG = load_scoring_config()


def scored(**overrides):
    report = make_report(**overrides)
    report["scores"] = calculate_scores(report["findings"], CONFIG)
    return report


class CellTests(unittest.TestCase):
    def test_pipe_escaped(self):
        self.assertEqual(cell("a|b"), "a\\|b")

    def test_newlines_collapsed(self):
        self.assertEqual(cell("a\n\n  b\tc"), "a b c")

    def test_empty(self):
        self.assertEqual(cell(None), "—")
        self.assertEqual(cell(""), "—")

    def test_bool(self):
        self.assertEqual(cell(True), "Yes")
        self.assertEqual(cell(False), "No")

    def test_numbers(self):
        self.assertEqual(cell(0), "0")
        self.assertEqual(cell(86), "86")


class RenderMarkdownTests(unittest.TestCase):
    def setUp(self):
        self.report = scored(
            findings=[
                make_finding("C1-01", "minor", finding="Minor one"),
                make_finding("C1-02", "severe", finding="Severe one"),
                make_finding("C1-03", "major", finding="Major one", confidence="unverified"),
                make_finding("C2-01", "trivial", finding="Other criterion"),
            ],
            summary="word " * 80,
            itemsToVerify=["Check the thing " * 20],
        )
        self.md = render_markdown(self.report, CONFIG)
        self.lines = self.md.split("\n")

    def test_single_h1(self):
        h1 = [l for l in self.lines if l.startswith("# ")]
        self.assertEqual(h1, ["# Measure 052: Test Measure"])

    def test_header_shows_cqf_skills_commit(self):
        self.assertIn("| cqf-skills commit | — |", self.md)  # absent → dash
        report = dict(self.report, environment={**self.report["environment"], "cqfSkills": "a6b309986960"})
        self.assertIn("| cqf-skills commit | a6b309986960 |", render_markdown(report, CONFIG))

    def test_sections(self):
        for heading in ("## Score", "## Findings", "## Items to Verify"):
            self.assertIn(heading, self.lines)

    def test_score_line(self):
        s = self.report["scores"]
        self.assertIn(f"**{s['overall']} / 100** — {s['band']}", self.md)

    def test_findings_sorted_by_severity(self):
        pos = {fid: self.md.index(f"| {fid} |") for fid in ("C1-01", "C1-02", "C1-03")}
        self.assertLess(pos["C1-02"], pos["C1-03"])  # severe before major
        self.assertLess(pos["C1-03"], pos["C1-01"])  # major before minor

    def test_same_severity_sorted_by_id(self):
        report = scored(findings=[make_finding("C1-02", "minor"), make_finding("C1-01", "minor")])
        md = render_markdown(report, CONFIG)
        self.assertLess(md.index("| C1-01 |"), md.index("| C1-02 |"))

    def test_criterion_groups_in_order(self):
        self.assertLess(self.md.index("### C1."), self.md.index("### C2."))
        self.assertNotIn("### C3.", self.md)

    def test_unverified_under_items_to_verify(self):
        tail = self.md.split("## Items to Verify")[1]
        self.assertIn("C1-03: Major one", tail)
        self.assertNotIn("C1-01: Minor one", tail)
        self.assertIn("Check the thing", tail)

    def test_no_long_lines_outside_tables(self):
        for line in self.lines:
            if line.startswith("|"):
                continue
            self.assertLessEqual(len(line), 100, line)

    def test_no_findings(self):
        md = render_markdown(scored(), CONFIG)
        self.assertIn("No findings.", md)
        self.assertIn("None.", md.split("## Items to Verify")[1])
        self.assertIn("**100 / 100**", md)

    def test_pipe_in_finding_escaped(self):
        report = scored(findings=[make_finding("C1-01", finding="a | b")])
        self.assertIn("a \\| b", render_markdown(report, CONFIG))

    def test_evidence_formatting(self):
        f = make_finding(
            "C1-01",
            evidence=[{"type": "spec", "ref": "Denominator", "page": 3, "note": "see here"}],
        )
        md = render_markdown(scored(findings=[f]), CONFIG)
        self.assertIn("spec: Denominator (p. 3) — see here", md)

    def test_data_element_section(self):
        report = scored(
            findings=[make_finding("C1-01")],
            dataElements=[
                {"name": "Age", "status": "mapped", "findingIds": ["C1-01"], "codeSystems": ["LOINC", "SNOMED"]}
            ],
        )
        md = render_markdown(report, CONFIG)
        self.assertIn("## Data Element Mapping", md)
        self.assertIn("LOINC, SNOMED", md)

    def test_no_specification(self):
        md = render_markdown(make_no_spec_report(), CONFIG)
        self.assertIn("## Status", md)
        self.assertNotIn("## Score", md)
        self.assertNotIn("## Findings", md)
        self.assertEqual(len([l for l in md.split("\n") if l.startswith("# ")]), 1)
        for line in md.split("\n"):
            if not line.startswith("|"):
                self.assertLessEqual(len(line), 100)


class SummaryRowTests(unittest.TestCase):
    def test_assessed(self):
        report = scored(
            findings=[
                make_finding("C1-01", "minor", confidence="unverified"),
                make_finding("C2-01", "severe"),
            ]
        )
        row = summary_row(report)
        self.assertEqual(list(row), SUMMARY_COLUMNS)
        self.assertEqual(row["measure"], "052")
        self.assertEqual(row["status"], "assessed")
        self.assertEqual(row["overall"], 40)
        self.assertEqual(row["band"], "Low feasibility")
        self.assertEqual(row["C1"], 97)
        self.assertEqual(row["C2"], 40)
        self.assertEqual(row["C3"], 100)
        self.assertEqual(row["minor"], 1)
        self.assertEqual(row["severe"], 1)
        self.assertEqual(row["trivial"], 0)
        self.assertEqual(row["unverified"], 1)
        self.assertEqual(row["specFile"], "specs/052.pdf")
        self.assertEqual(row["runDate"], "2026-12-10")

    def test_no_specification(self):
        row = summary_row(make_no_spec_report())
        self.assertEqual(list(row), SUMMARY_COLUMNS)
        self.assertEqual(row["status"], "no-specification")
        self.assertEqual(row["specFile"], "")
        blank = ["overall", "band", "C1", "C2", "C3", "C4", "C5", *SEVERITIES, "unverified"]
        for col in blank:
            self.assertEqual(row[col], "", col)

    def test_columns_order(self):
        self.assertEqual(SUMMARY_COLUMNS[:5], ["measure", "title", "status", "overall", "band"])
        self.assertEqual(SUMMARY_COLUMNS[-3:], ["specFile", "aiModel", "runDate"])


if __name__ == "__main__":
    unittest.main()
