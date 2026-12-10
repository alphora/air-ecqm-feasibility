import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from feasibility.template_parser import parse_pages, parse_spec_text  # noqa: E402

FOOTER = """Version 10.0
December 2025
CPT only copyright 2025 American Medical Association. All rights reserved.
Page {n} of 16
"""

# Modelled on 052 page 3: three Denominator Exceptions, then Performance Not Met, then
# submission criteria 2 whose denominator lists codes under no population label.
P052_3 = """\
OR
Denominator Exception:  Documentation of medical reason(s) for not documenting and
reviewing spirometry results (e.g., patients with dementia) (M1215)
OR
Denominator Exception: No history of spirometry results with confirmed airflow
obstruction (FEV1/FVC < 70%) and present spirometry is
≥ 70% (M1213)
OR
Denominator Exception:  Documentation of system reason(s) for not documenting and
reviewing spirometry results (M1217)
OR
Performance Not Met: No spirometry results with confirmed airflow obstruction
(FEV1/FVC < 70%) documented (M1216)

AND
SUBMISSION CRITERIA 2: PATIENTS DIAGNOSED WITH COPD WHO ARE SYMPTOMATIC.
DENOMINATOR (CRITERIA 2):
All patients aged 18 years and older with a diagnosis of COPD.

Denominator Criteria 2 (Eligible Cases):
Diagnosis for COPD (ICD-10-CM): J41.0, J44.89, J44.9
AND
Patient encounter during the performance period (CPT): 99202, 99203
WITHOUT
Encounters conducted via telehealth: M1426
AND
Spirometry results documented (FEV1/FVC < 70%): G8924

NUMERATOR NOTE:
Denominator Exception(s) are determined on the date of the denominator eligible encounter.
""" + FOOTER.format(n=3)

# Modelled on 398 page 3: a Denominator Exclusion list, then two numerator components. The
# second component's Performance Not Met continues on the next page.
P398_3 = """\
DENOMINATOR EXCLUSIONS:
Patient died prior to the end of the performance period: M1458
OR
Patient was in hospice or receiving palliative care services: M1459

Reference Coding:
Denominator Exclusion for chronic obstructive pulmonary disease [M1460] may be defined by
the following coding: E84.0, J44.9, J96.00

NUMERATOR (ALL OR NOTHING):
The number of asthma patients who meet ALL of the following targets.

Numerator Options:
Each component should be submitted.

COMPONENT 1:
Asthma well-controlled

Component Options:
Performance Met: Asthma well-controlled based on the ACT, C-ACT, ACQ, or
ATAQ score and results documented (G9432)
OR
Performance Not Met: Asthma not well-controlled based on the ACT, C-ACT, ACQ,
or ATAQ score, OR specified asthma control tool not used,
reason not given (G9434)

AND

COMPONENT 2:
Patient not at elevated risk of exacerbation

NUMERATOR NOTE:
To meet performance for this component, the sum must be less than two.

Component Options:
Performance Met: Total number of emergency department visits and inpatient
hospitalizations less than two in the past 12 months (G9521)
OR
Performance Not Met: Total number of emergency department visits
""" + FOOTER.format(n=3)

P398_4 = """\
hospitalizations equal to or greater than two OR patient not screened (G9522)

RATIONALE:
Roughly 7% of adults and children are living with asthma. See G9999 for nothing.
""" + FOOTER.format(n=4)

SAMPLE = """\
Performance Rate equals Performance Met (a equals 50 patients) divided by
Denominator (d equals 100 patients) minus Performance Not Met
"""


def doc(*pages, image_only=None):
    header = "<!-- source: spec.pdf; engine: pypdf 7.3.1 -->\n"
    if image_only:
        header += f"<!-- image-only pages: {', '.join(map(str, image_only))} -->\n"
    return header + "".join(f"\n<!-- page: {n} -->\n\n{t}\n" for n, t in enumerate(pages, 1))


def blocks_of(parse):
    return [(b.label, b.page, b.code_values) for b in parse.blocks]


class Layout052Tests(unittest.TestCase):
    def setUp(self):
        self.parse = parse_pages({3: P052_3})

    def test_each_code_goes_to_its_own_label(self):
        self.assertEqual(blocks_of(self.parse), [
            ("denominator-exception", 3, ["M1215"]),
            ("denominator-exception", 3, ["M1213"]),
            ("denominator-exception", 3, ["M1217"]),
            ("performance-not-met", 3, ["M1216"]),
        ])

    def test_no_flags(self):
        self.assertEqual(self.parse.flags, [])

    def test_block_text_drops_connectors_and_footer(self):
        last = self.parse.blocks[-1]
        self.assertTrue(last.text.startswith("No spirometry results"))
        self.assertTrue(last.text.endswith("(M1216)"))

    def test_criteria_two_denominator_codes_are_unplaced_and_not_flagged(self):
        unplaced = {c.code for c in self.parse.unplaced}
        self.assertTrue({"J41.0", "99202", "M1426", "G8924"} <= unplaced)
        self.assertFalse(any(f.kind == "unplaced-code" for f in self.parse.flags))

    def test_denominator_exception_sentence_is_not_a_label(self):
        self.assertEqual(len(self.parse.blocks), 4)

    def test_heading_ends_the_last_block(self):
        self.assertNotIn("J44.9", self.parse.blocks[-1].code_values)


class Layout398Tests(unittest.TestCase):
    def setUp(self):
        self.parse = parse_pages({3: P398_3, 4: P398_4})

    def test_blocks_and_codes(self):
        self.assertEqual(blocks_of(self.parse), [
            ("denominator-exclusion", 3, ["M1458", "M1459", "M1460", "E84.0", "J44.9", "J96.00"]),
            ("performance-met", 3, ["G9432"]),
            ("performance-not-met", 3, ["G9434"]),
            ("performance-met", 3, ["G9521"]),
            ("performance-not-met", 3, ["G9522"]),
        ])

    def test_block_continues_on_next_page(self):
        last = self.parse.blocks[-1]
        self.assertEqual(last.page, 3)
        self.assertEqual(last.codes[0].page, 4)
        self.assertEqual(last.pages, [3, 4])

    def test_sections_follow_the_nearest_heading(self):
        # "Numerator Options:" is not a label; "NUMERATOR NOTE:" is a heading inside component 2.
        self.assertEqual([b.section for b in self.parse.blocks[1:]],
                         ["component", "component", "numerator", "numerator"])

    def test_code_in_rationale_is_not_flagged(self):
        self.assertEqual(self.parse.flags, [])
        self.assertIn("G9999", {c.code for c in self.parse.unplaced})

    def test_page_0_ignored_and_pages_counted(self):
        parse = parse_pages({0: "<!-- header -->", 3: P398_3, 4: P398_4})
        self.assertEqual(parse.page_count, 2)


class FlagTests(unittest.TestCase):
    def kinds(self, parse):
        return [f.kind for f in parse.flags]

    def test_docling_style_detached_labels(self):
        # Labels listed first, the criteria text and codes afterwards (the 052 p3 failure).
        page = """\
OR
Denominator Exception:
OR
Denominator Exception:
Performance Not Met:
Documentation of medical reason(s) (M1215)
No history of spirometry (M1213)
"""
        parse = parse_pages({3: page})
        self.assertEqual(sorted(self.kinds(parse)),
                         ["block-code-count"] * 3 + ["empty-label"] * 2)
        self.assertEqual(sorted(parse.flagged_blocks()), [0, 1, 2])
        counts = [f.message for f in parse.flags if f.kind == "block-code-count"]
        self.assertTrue(any("0 codes" in m for m in counts))
        self.assertTrue(any("2 codes ['M1215', 'M1213']" in m for m in counts))

    def test_several_codes_in_one_single_code_block(self):
        parse = parse_pages({2: "Performance Met: first (G9432) and second (G9434)\n"})
        self.assertEqual(self.kinds(parse), ["block-code-count"])
        self.assertEqual(parse.flags[0].page, 2)
        self.assertEqual(parse.flags[0].block, 0)

    def test_repeated_code_counts_once(self):
        parse = parse_pages({2: "Performance Met: G9432 text (G9432)\n"})
        self.assertEqual(parse.flags, [])

    def test_no_code_in_single_code_block(self):
        parse = parse_pages({2: "Denominator Exception: some reason without a code\n"})
        self.assertEqual(self.kinds(parse), ["block-code-count"])

    def test_exclusion_blocks_may_hold_many_or_no_codes(self):
        text = "DENOMINATOR EXCLUSIONS: A\nNumerator Exclusion: none listed\n"
        self.assertEqual(parse_pages({2: text}).flags, [])

    def test_label_without_text_is_flagged(self):
        parse = parse_pages({2: "Performance Met:\nOR\n" + FOOTER.format(n=2) + "Performance Not Met: x (G1)\n"})
        self.assertIn("empty-label", self.kinds(parse))

    def test_unplaced_quality_code_in_numerator_section(self):
        page = "NUMERATOR:\nPatients who were screened: G9432\nPerformance Met: ok (G9433)\n"
        parse = parse_pages({2: page})
        self.assertEqual(self.kinds(parse), ["unplaced-code"])
        self.assertIn("G9432", parse.flags[0].message)
        self.assertIsNone(parse.flags[0].block)

    def test_unplaced_billing_code_in_numerator_not_flagged(self):
        parse = parse_pages({2: "NUMERATOR:\nVisit (CPT): 99213, J44.9\n"})
        self.assertEqual(parse.flags, [])

    def test_unplaced_quality_code_in_denominator_not_flagged(self):
        parse = parse_pages({2: "DENOMINATOR:\nTelehealth: M1426\n"})
        self.assertEqual(parse.flags, [])

    def test_prose_mentions_are_not_labels(self):
        parse = parse_pages({9: SAMPLE})
        self.assertEqual(parse.blocks, [])

    def test_cpt_ii_codes_are_found(self):
        parse = parse_pages({2: "Performance Met: BMI documented (3008F)\n"})
        self.assertEqual(blocks_of(parse), [("performance-met", 2, ["3008F"])])


class DocumentTests(unittest.TestCase):
    def test_parse_spec_text_reads_markers_and_image_only_header(self):
        parse = parse_spec_text(doc(P398_3, P398_4, "", image_only=[3]))
        self.assertEqual(parse.page_count, 3)
        self.assertEqual(parse.image_only_pages, [3])
        self.assertEqual(len(parse.blocks), 5)
        self.assertEqual(parse.blocks[0].page, 1)

    def test_criteria_ids_follow_headings(self):
        parse = parse_spec_text(doc(
            "SUBMISSION CRITERIA 1: A\nDENOMINATOR (CRITERIA 1):\nx\nPerformance Met: a (G9001)\n",
            "SUBMISSION CRITERIA 2: B\nDENOMINATOR (CRITERIA 2):\nx\nPerformance Met: b (G9002)\n"))
        self.assertEqual([b.criteria for b in parse.blocks], ["1", "2"])

    def test_no_criteria_headings_gives_none(self):
        self.assertIsNone(parse_pages({1: "Performance Met: a (G9001)\n"}).blocks[0].criteria)

    def test_to_dict_is_json_serialisable(self):
        parse = parse_pages({3: P398_3, 4: P398_4})
        data = json.loads(json.dumps(parse.to_dict()))
        self.assertEqual(data["pageCount"], 2)
        first = data["blocks"][1]
        self.assertEqual(first["label"], "performance-met")
        self.assertEqual(first["codes"], [{"code": "G9432", "page": 3}])
        self.assertIs(first["flagged"], False)

    def test_empty_input(self):
        parse = parse_spec_text("")
        self.assertEqual((parse.blocks, parse.flags, parse.page_count), ([], [], 0))


if __name__ == "__main__":
    unittest.main()
