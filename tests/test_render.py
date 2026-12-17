import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility.render import SUMMARY_COLUMNS, bullet, first_sentence, inline, cell, paragraph, render_markdown, render_summary, summary_row  # noqa: E402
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


class InlineTests(unittest.TestCase):
    URL = "http://fhir.org/guides/onc/us-quality-core/StructureDefinition/us-quality-core-observation"

    def test_bare_url_wrapped(self):
        self.assertEqual(inline(f"see {self.URL} here"), f"see <{self.URL}> here")

    def test_bare_email_wrapped(self):
        """markdownlint MD034: a licensing contact address must not render bare."""
        self.assertEqual(
            inline("contact measurement@asco.org for terms"),
            "contact <measurement@asco.org> for terms",
        )
        self.assertEqual(inline("info@sitcancer.org"), "<info@sitcancer.org>")

    def test_email_already_wrapped_or_linked_is_left_alone(self):
        for text in (
            "<measurement@asco.org>",
            "<mailto:measurement@asco.org>",
            "see [ASCO](mailto:measurement@asco.org)",
            "use `measurement@asco.org` here",
        ):
            with self.subTest(text=text):
                self.assertEqual(inline(text), text)

    def test_non_email_at_signs_untouched(self):
        self.assertEqual(inline("adverse-event-severity@4.0.1"), "adverse-event-severity@4.0.1")
        self.assertEqual(inline("version 0.5.0 @ 2026"), "version 0.5.0 @ 2026")

    def test_trailing_punctuation_left_outside(self):
        for punct in (".", ",", ";", ":", "?", "!"):
            with self.subTest(punct=punct):
                self.assertEqual(inline(f"see {self.URL}{punct}"), f"see <{self.URL}>{punct}")

    def test_already_linked_untouched(self):
        for text in (f"<{self.URL}>", f"[x]({self.URL})", f"`{self.URL}`"):
            with self.subTest(text=text):
                self.assertEqual(inline(text), text)

    def test_https_and_multiple(self):
        text = "a https://cts.nlm.nih.gov/fhir/ValueSet/2.16.840.1.113883.3.526.3.1492 b http://loinc.org"
        self.assertEqual(
            inline(text),
            "a <https://cts.nlm.nih.gov/fhir/ValueSet/2.16.840.1.113883.3.526.3.1492> b <http://loinc.org>",
        )

    def test_url_in_parentheses_is_linked(self):
        self.assertEqual(inline(f"profile ({self.URL})"), f"profile (<{self.URL}>)")
        self.assertEqual(inline(f"({self.URL} was not supported)"), f"(<{self.URL}> was not supported)")

    def test_markdown_link_target_untouched(self):
        self.assertEqual(inline(f"see [the profile]({self.URL})"), f"see [the profile]({self.URL})")

    def test_angle_brackets_escaped(self):
        self.assertEqual(inline("[USQualityCore.<Type>]"), "[USQualityCore.\\<Type\\>]")
        self.assertEqual(inline("age >= 40 and a < b"), "age \\>= 40 and a \\< b")

    def test_asterisks_escaped(self):
        self.assertEqual(inline("99393* and 99394* only"), "99393\\* and 99394\\* only")
        self.assertEqual(inline("use `a*b` here"), "use `a*b` here")

    def test_code_span_untouched(self):
        self.assertEqual(inline("use `List<Type>` here"), "use `List<Type>` here")
        self.assertEqual(inline(f"`{self.URL}` and <x>"), f"`{self.URL}` and \\<x\\>")

    def test_no_url(self):
        self.assertEqual(inline("Code 3044F, OID 2.16.840.1"), "Code 3044F, OID 2.16.840.1")

    def test_cell_wraps_url_and_escapes_pipe(self):
        self.assertEqual(cell(f"{self.URL} | x"), f"<{self.URL}> \\| x")

    def test_wrapping_never_splits_url(self):
        text = "word " * 18 + self.URL + " end"
        for lines in (paragraph(text), bullet(text)):
            self.assertTrue(any(f"<{self.URL}>" in line for line in lines), lines)

    def test_wrapping_never_splits_at_hyphen(self):
        lines = paragraph("x " * 45 + "us-quality-core-observation-clinical-result")
        self.assertIn("us-quality-core-observation-clinical-result", lines[-1])


class FirstSentenceTests(unittest.TestCase):
    def test_cases(self):
        self.assertEqual(first_sentence("One. Two."), "One.")
        self.assertEqual(first_sentence("No stop"), "No stop")
        self.assertEqual(first_sentence("Version 2.16.840 is used. Next."), "Version 2.16.840 is used.")
        self.assertEqual(first_sentence("Why?\nBecause."), "Why?")
        self.assertEqual(first_sentence("From Elizabeth F. Juniper. Next."), "From Elizabeth F. Juniper.")

    def test_long_sentence_cut_at_word_boundary(self):
        out = first_sentence("abcdefghij " * 30)
        self.assertTrue(out.endswith("abcdefghij…"), out)
        self.assertLessEqual(len(out), 201)

    def test_long_word_without_spaces_truncated(self):
        out = first_sentence("x" * 300)
        self.assertEqual(len(out), 200)
        self.assertTrue(out.endswith("…"))


class RenderMarkdownTests(unittest.TestCase):
    def setUp(self):
        self.report = scored(
            findings=[
                make_finding("052-C1-01", "minor", finding="Minor one"),
                make_finding("052-C1-02", "severe", finding="Severe one"),
                make_finding("052-C1-03", "major", finding="Major one", confidence="unverified"),
                make_finding("052-C2-01", "trivial", finding="Other criterion"),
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

    def test_findings_sorted_by_id_not_severity(self):
        pos = {fid: self.md.index(f"#### {fid}\n") for fid in ("052-C1-01", "052-C1-02", "052-C1-03")}
        self.assertLess(pos["052-C1-01"], pos["052-C1-02"])  # minor 01 before severe 02
        self.assertLess(pos["052-C1-02"], pos["052-C1-03"])

    def test_sorted_by_id_whatever_the_input_order(self):
        ids = ["052-C1-10", "052-C1-02", "052-C1-01", "052-C1-09"]
        report = scored(findings=[make_finding(i, "minor") for i in ids])
        md = render_markdown(report, CONFIG)
        pos = [md.index(f"#### {i}\n") for i in sorted(ids)]
        self.assertEqual(pos, sorted(pos))

    def test_finding_is_a_subsection_not_a_table(self):
        f = make_finding(
            "052-C1-01", "moderate", finding="Text here.", recommendation="Do this.",
            evidence=[{"type": "spec", "ref": "Numerator", "page": 2}, {"type": "code", "ref": "M1227"}],
        )
        md = render_markdown(scored(findings=[f]), CONFIG)
        section = md.split("#### 052-C1-01\n")[1].split("\n## ")[0]
        self.assertIn("- **Severity:** Moderate", section)
        self.assertIn("- **Confidence:** verified", section)
        self.assertIn("**Finding:** Text here.", section)
        self.assertIn("**Evidence:**\n\n- spec: Numerator (p. 2)\n- code: M1227", section)
        self.assertIn("**Recommendation:** Do this.", section)
        self.assertNotIn("| ID | Severity |", md)

    def test_no_recommendation_line_when_absent(self):
        md = render_markdown(scored(findings=[make_finding("052-C1-01")]), CONFIG)
        self.assertNotIn("**Recommendation:**", md)

    def test_score_links_to_finding_anchors(self):
        report = scored(findings=[make_finding("052-C3-01", "major"), make_finding("052-C5-01", "major")])
        score = render_markdown(report, CONFIG).split("## Score")[1].split("## Summary")[0]
        self.assertIn("[052-C3-01](#052-c3-01)", score)
        self.assertIn("[052-C5-01](#052-c5-01)", score)

    def test_reading_guide_in_report(self):
        guide = " ".join(self.md.split("## Reading This Report")[1].split("\n## ")[0].split())
        self.assertIn("`<measure>-<criterion>-<index>`", guide)
        self.assertIn("052-C3-01", guide)
        self.assertIn("[the criteria](../../rubric/criteria.md)", guide)
        self.assertIn("[severity and scoring](../../rubric/severity-and-scoring.md)", guide)
        self.assertIn("C1 Terminology (VSAC)", guide)
        raw = self.md.split("## Reading This Report")[1].split("\n## ")[0]
        self.assertIn("- **Criteria** (see [the criteria](../../rubric/criteria.md)):\n  - C1 Terminology (VSAC)\n", raw)
        self.assertIn("  - C5 Other Concerns — non-technical; doesn't change the score\n", raw)
        self.assertIn("- **Severity** (see [severity and scoring](../../rubric/severity-and-scoring.md)):\n"
                      "  - Trivial — mechanical work, no decision needed\n", raw)
        self.assertIn("  - Severe — blocks faithful conversion\n- **Score:** the most serious", raw)
        self.assertIn("- **Finding IDs** are", guide)  # bold, not escaped
        self.assertNotIn("\\*", guide)
        self.assertLess(self.md.index("## Reading This Report"), self.md.index("## Header"))

    def test_criterion_groups_in_order(self):
        self.assertLess(self.md.index("### C1."), self.md.index("### C2."))
        self.assertNotIn("### C3.", self.md)

    def test_unverified_under_items_to_verify(self):
        tail = self.md.split("## Items to Verify")[1]
        self.assertIn("052-C1-03: Major one", tail)
        self.assertNotIn("052-C1-01: Minor one", tail)
        self.assertIn("Check the thing", tail)

    def test_no_long_lines_outside_tables(self):
        for line in self.lines:
            if line.startswith("|"):
                continue
            self.assertLessEqual(len(line), 100, line)

    def test_urls_in_findings_and_summary_are_links(self):
        url = "http://fhir.org/guides/onc/us-quality-core/StructureDefinition/us-quality-core-procedure"
        f = make_finding("052-C2-01", finding=f"Use {url}.", evidence=[{"type": "profile", "ref": url}])
        md = render_markdown(scored(findings=[f], summary=f"See {url}."), CONFIG)
        self.assertNotIn(f" {url}", md)
        self.assertIn(f"<{url}>", md)

    def test_score_explains_class_workload_and_flags(self):
        report = scored(
            findings=[
                make_finding("052-C3-01", "major"),
                make_finding("052-C5-01", "major", finding="Licensed instrument. Needs permission."),
                make_finding("052-C5-02", "minor"),
            ]
        )
        md = render_markdown(report, CONFIG)
        score = md.split("## Score")[1].split("## Summary")[0]
        flat = " ".join(score.split())
        self.assertIn("most serious C1–C4 finding is major ([052-C3-01](#052-c3-01))", flat)
        self.assertIn("Workload is 15 points over the C1–C4 findings", flat)
        self.assertIn("**Flags**", score)
        self.assertIn("- [052-C5-01](#052-c5-01) (major): Licensed instrument.", score)
        self.assertNotIn("Needs permission", score)
        self.assertNotIn("052-C5-02", score)

    def test_plural_when_several_findings_set_the_class(self):
        report = scored(findings=[make_finding("052-C1-01", "moderate"), make_finding("052-C2-01", "moderate")])
        self.assertIn("findings are moderate ([052-C1-01](#052-c1-01), [052-C2-01](#052-c2-01))", render_markdown(report, CONFIG))

    def test_blocked_measure_says_so(self):
        report = scored(
            findings=[make_finding("052-C1-01", "minor"), make_finding("052-C5-01", "severe", finding="Licence forbids it. More.")]
        )
        score = render_markdown(report, CONFIG).split("## Score")[1].split("## Summary")[0]
        self.assertIn("**Blocked by a non-technical issue.**", score)
        self.assertIn("- [052-C5-01](#052-c5-01) (severe): Licence forbids it.", score)
        self.assertNotIn("**Flags**", score)

    def test_score_without_class_findings_or_flags(self):
        md = render_markdown(scored(findings=[make_finding("052-C5-01", "moderate")]), CONFIG)
        score = md.split("## Score")[1].split("## Summary")[0]
        self.assertIn("There are no C1–C4 findings, so the class is High.", score)
        self.assertNotIn("**Flags**", score)

    def test_minor_only_class_names_the_findings(self):
        md = render_markdown(scored(findings=[make_finding("052-C1-01", "minor")]), CONFIG)
        self.assertIn("most serious C1–C4 finding is minor ([052-C1-01](#052-c1-01))", " ".join(md.split()))

    def test_unverified_not_duplicated_when_already_listed(self):
        report = scored(
            findings=[
                make_finding("052-C4-03", "minor", finding="Scoring list", confidence="unverified"),
                make_finding("052-C4-13", "minor", finding="Other one", confidence="unverified"),
            ],
            itemsToVerify=["Confirm the MADiE scoring list (052-C4-03)."],
        )
        tail = render_markdown(report, CONFIG).split("## Items to Verify")[1]
        self.assertEqual(tail.count("052-C4-03"), 1)
        self.assertIn("052-C4-13: Other one", tail)  # 052-C4-03 in the text doesn't match 052-C4-13

    def test_no_findings(self):
        md = render_markdown(scored(), CONFIG)
        self.assertIn("No findings.", md)
        self.assertIn("None.", md.split("## Items to Verify")[1])
        self.assertIn("**100 / 100**", md)

    def test_pipe_in_finding_escaped(self):
        report = scored(findings=[make_finding("052-C1-01", finding="a | b")])
        self.assertIn("**Finding:** a | b", render_markdown(report, CONFIG))

    def test_evidence_formatting(self):
        f = make_finding(
            "052-C1-01",
            evidence=[{"type": "spec", "ref": "Denominator", "page": 3, "note": "see here"}],
        )
        md = render_markdown(scored(findings=[f]), CONFIG)
        self.assertIn("- spec: Denominator (p. 3) — see here", md)

    def test_data_element_section(self):
        report = scored(
            findings=[make_finding("052-C1-01")],
            dataElements=[
                {"name": "Age", "status": "mapped", "findingIds": ["052-C1-01"], "codeSystems": ["LOINC", "SNOMED"]}
            ],
        )
        md = render_markdown(report, CONFIG)
        self.assertIn("## Data Element Mapping", md)
        self.assertIn("LOINC, SNOMED", md)

    def test_direct_mapping_and_criterion_without_findings(self):
        # ADR-0014: a direct mapping has no finding, so its Findings cell is a dash, and a
        # criterion with no findings has no heading under Findings but keeps its sub-score.
        report = scored(
            findings=[make_finding("052-C1-01", "moderate")],
            dataElements=[
                {"name": "Spirometry result", "profile": "Observation Clinical Result",
                 "element": "valueQuantity", "status": "mapped"}
            ],
        )
        md = render_markdown(report, CONFIG)
        self.assertIn(
            "| Spirometry result | — | Observation Clinical Result | valueQuantity | — | — | mapped | — |", md
        )
        self.assertNotIn("### C2.", md)
        self.assertIn("| C2. Data Model (US Quality Core 0.5.0) | 100 |", md)

    def test_no_specification(self):
        md = render_markdown(make_no_spec_report(), CONFIG)
        self.assertIn("## Status", md)
        self.assertNotIn("## Score", md)
        self.assertNotIn("## Findings", md)
        self.assertEqual(len([l for l in md.split("\n") if l.startswith("# ")]), 1)
        for line in md.split("\n"):
            if not line.startswith("|"):
                self.assertLessEqual(len(line), 100)


class RenderSummaryTests(unittest.TestCase):
    def setUp(self):
        def measure(number, findings):
            r = scored(findings=findings)
            r["measure"] = dict(r["measure"], number=number, title=f"Measure {number}")
            return r

        self.reports = [
            measure("100", [make_finding("052-C1-01", "moderate")]),
            measure("200", [make_finding("052-C1-01", "minor"), make_finding("052-C5-01", "major", finding="Needs a licence. X.")]),
            measure("300", [make_finding("052-C1-01", "minor"), make_finding("052-C5-01", "severe", finding="Licence forbids it.")]),
            make_no_spec_report(),
        ]
        self.md = render_summary(self.reports, CONFIG)

    def section(self, heading):
        return self.md.split(f"## {heading}")[1].split("\n## ")[0]

    def test_single_h1_and_sections(self):
        lines = self.md.split("\n")
        self.assertEqual([l for l in lines if l.startswith("# ")], ["# Feasibility Summary"])
        for h in ("## Measures by Effort Class", "## Blocked by Non-Technical Issues", "## Not Assessed"):
            self.assertIn(h, lines)

    def test_ranked_by_score_and_blocked_excluded(self):
        ranked = self.section("Measures by Effort Class")
        self.assertLess(ranked.index("| 200 |"), ranked.index("| 100 |"))  # High before Moderate
        self.assertNotIn("| 300 |", ranked)
        self.assertIn("052-C5-01: Needs a licence.", ranked)

    def test_summary_links_ids_to_report_anchors(self):
        md = render_summary(self.reports, CONFIG, {"100": "100-x/100.md", "200": "200-y/200.md"})
        self.assertIn("[052-C1-01](100-x/100.md#052-c1-01)", md)
        self.assertIn("[052-C5-01](200-y/200.md#052-c5-01): Needs a licence.", md)

    def test_blocked_section(self):
        blocked = self.section("Blocked by Non-Technical Issues")
        self.assertIn("| 300 |", blocked)
        self.assertIn("052-C5-01: Licence forbids it.", blocked)
        self.assertNotIn("| 200 |", blocked)

    def test_not_assessed(self):
        self.assertIn("No specification document available", self.section("Not Assessed"))

    def test_reading_guide_in_summary(self):
        guide = " ".join(self.md.split("## Reading This Report")[1].split("\n## ")[0].split())
        self.assertIn("[the criteria](../rubric/criteria.md)", guide)
        self.assertIn("[severity and scoring](../rubric/severity-and-scoring.md)", guide)

    def test_empty_sections_say_none(self):
        md = render_summary([], CONFIG)
        self.assertEqual(md.count("None."), 3)
        self.assertIn("## Reading This Report", md)

    def test_no_long_lines_outside_tables(self):
        for line in self.md.split("\n"):
            if not line.startswith("|"):
                self.assertLessEqual(len(line), 100, line)


class SummaryRowTests(unittest.TestCase):
    def test_assessed(self):
        report = scored(
            findings=[
                make_finding("052-C1-01", "minor", confidence="unverified"),
                make_finding("052-C2-01", "severe"),
            ]
        )
        row = summary_row(report)
        self.assertEqual(list(row), SUMMARY_COLUMNS)
        self.assertEqual(row["measure"], "052")
        self.assertEqual(row["status"], "assessed")
        self.assertEqual(row["overall"], 30)  # severe class: 39 − 39 × 33/150 = 30.4
        self.assertEqual(row["band"], "Not feasible without significant change")
        self.assertEqual(row["workload"], 33)
        self.assertEqual(row["classSetBy"], "052-C2-01")
        self.assertEqual(row["flags"], "")
        self.assertEqual(row["blockedBy"], "")
        self.assertEqual(row["C1"], 97)
        self.assertEqual(row["C2"], 39)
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
