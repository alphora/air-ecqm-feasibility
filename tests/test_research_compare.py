"""Tests for the scoring functions in research/pdf-conversion/compare.py.

Only the standard-library scoring half is imported; no PDF library is needed.
The sample texts are short synthetic snippets in the shape of the CMS MIPS CQM template.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "pdf-conversion"))

import compare  # noqa: E402

PLAIN_052_P3 = """\
OR
Denominator Exception:
Documentation of medical reason(s) (M1215)
OR
Denominator Exception:
No history of spirometry (M1213)
OR
Performance Not Met:
No spirometry results (M1216)
"""

# Docling's 052 page 3 failure: the labels are listed together, then all the criteria lines.
DOCLING_052_P3 = """\
OR

Denominator Exception:

OR

Denominator Exception:

Performance Not Met:

Documentation of medical reason(s) (M1215)

No history of spirometry (M1213)

No spirometry results (M1216)
"""

CODES_052 = [
    {"code": "M1215", "usedIn": ["1:denominator-exception"], "pages": [3]},
    {"code": "M1213", "usedIn": ["1:denominator-exception"], "pages": [3]},
    {"code": "M1216", "usedIn": ["1:performance-not-met"], "pages": [3]},
]


class FindLabelsTests(unittest.TestCase):
    def kinds(self, text):
        return [label for _, label in compare.find_labels(text) if label]

    def test_plain_labels_with_colon(self):
        self.assertEqual(
            self.kinds("Performance Met:\nx\nDenominator Exception: y\nPerformance Not Met:"),
            ["performance-met", "denominator-exception", "performance-not-met"],
        )

    def test_not_met_is_not_read_as_met(self):
        self.assertEqual(self.kinds("Performance Not Met:"), ["performance-not-met"])

    def test_case_and_variants(self):
        self.assertEqual(self.kinds("DENOMINATOR EXCLUSIONS:"), ["denominator-exclusion"])
        self.assertEqual(self.kinds("Denominator Exclusion"), ["denominator-exclusion"])
        self.assertEqual(self.kinds("numerator exclusion:"), ["numerator-exclusion"])
        self.assertEqual(
            self.kinds("Performance Met (component 1):"), ["performance-met"]
        )

    def test_prose_mentions_are_not_labels(self):
        for prose in (
            "Denominator Exception(s) are determined on the date of the encounter.",
            "Patients with Performance Met for Submission Criteria 1 who had a score.",
            "Performance Not Met (c2 equals 5 patients) divided by the Denominator.",
            "Denominator Exclusion for chronic obstructive pulmonary disease [M1460]",
        ):
            self.assertEqual(self.kinds(prose), [], prose)

    def test_markdown_table_cells(self):
        row = "| OR Denominator Exception: | Documentation of reason (G8854) |"
        self.assertEqual(self.kinds(row), ["denominator-exception"])

    def test_merged_lines_and_emphasis(self):
        text = compare.clean("**_Denominator Exception:_** text (M1) **<u>OR</u>** **_Performance Not Met:_** y")
        self.assertEqual(self.kinds(text), ["denominator-exception", "performance-not-met"])

    def test_heading_resets_scope(self):
        text = "Performance Not Met:\nx (G1)\nDENOMINATOR (CRITERIA 2):\nM1021 may be used"
        offset = text.index("M1021")
        self.assertIsNone(compare.nearest_preceding_label(text, offset))


class FindCodeTests(unittest.TestCase):
    def test_whole_token_only(self):
        self.assertEqual(compare.find_code("J44.89, J44.9", "J44.9"), [8])
        self.assertEqual(compare.find_code("J44.89", "J44.8"), [])
        self.assertEqual(compare.find_code("992130", "99213"), [])
        self.assertEqual(compare.find_code("(M1215)", "M1215"), [1])
        self.assertEqual(compare.find_code("99393*, 99394*", "99393"), [0])

    def test_split_code_is_not_found(self):
        # pypdf layout mode inserts spaces inside tokens: "(M     1214)"
        self.assertEqual(compare.find_code("reviewed(M     1214)", "M1214"), [])


class CodeRecallTests(unittest.TestCase):
    def test_recall_counts_only_cited_pages(self):
        codes = [
            {"code": "G8842", "pages": [2]},
            {"code": "G8843", "pages": [3]},
            {"code": "G8844", "pages": [3]},
        ]
        pages = {2: "Performance Met: x (G8842)", 3: "x (G8843)", 4: "x (G8844)"}
        found, total, missing = compare.code_recall(pages, codes)
        self.assertEqual((found, total), (2, 3))
        self.assertEqual(missing, ["G8844@[3]"])


class LabelAssociationTests(unittest.TestCase):
    def test_correct_page_scores_full(self):
        correct, total, fails = compare.score_labels({3: PLAIN_052_P3}, CODES_052)
        self.assertEqual((correct, total, fails), (3, 3, []))

    def test_detached_labels_fail_like_docling_052_p3(self):
        correct, total, fails = compare.score_labels({3: DOCLING_052_P3}, CODES_052)
        self.assertEqual((correct, total), (1, 3))  # only M1216 is right
        self.assertTrue(any("M1215 expected denominator-exception, got performance-not-met" in f for f in fails))
        self.assertTrue(any("M1213" in f for f in fails))

    def test_table_row_spill_fails(self):
        # Docling 277 p3: the end of the exception text (with G8843) lands in the next row.
        text = (
            "| Denominator Exception: | Documentation of reason for not measuring |\n"
            "| Performance Not Met: | cover the expense) (G8843) AHI not measured (G8844) |\n"
        )
        codes = [
            {"code": "G8843", "usedIn": ["1:denominator-exception"], "pages": [3]},
            {"code": "G8844", "usedIn": ["1:performance-not-met"], "pages": [3]},
        ]
        correct, total, fails = compare.score_labels({3: text}, codes)
        self.assertEqual((correct, total), (1, 2))
        self.assertIn("G8843", fails[0])

    def test_wrong_occurrence_fails_even_if_one_is_right(self):
        text = "Performance Met:\nx (G1)\nPerformance Not Met:\ny (G1)"
        codes = [{"code": "G1", "usedIn": ["1:performance-met"], "pages": [1]}]
        correct, _, fails = compare.score_labels({1: text}, codes)
        self.assertEqual(correct, 0)
        self.assertIn("performance-not-met", fails[0])

    def test_unlabelled_uses_are_ignored(self):
        codes = [{"code": "99213", "usedIn": ["1:denominator", "1:numerator"], "pages": [2]}]
        self.assertEqual(compare.score_labels({2: "99213"}, codes), (0, 0, []))

    def test_missing_code_is_a_failure(self):
        codes = [{"code": "G1", "usedIn": ["1:performance-met"], "pages": [1]}]
        correct, total, fails = compare.score_labels({1: "Performance Met:"}, codes)
        self.assertEqual((correct, total), (0, 1))
        self.assertIn("not found", fails[0])

    def test_population_code_ids_add_ground_truth(self):
        extract = {
            "codes": [{"id": "K1", "code": "M1347", "usedIn": ["2:numerator"], "pages": [6]}],
            "submissionCriteria": [
                {"id": "2", "populations": [
                    {"type": "performance-met", "text": "", "pages": [6], "codeIds": ["K1"]},
                ]},
            ],
        }
        merged = compare.with_population_uses(extract)
        self.assertEqual(merged["codes"][0]["usedIn"], ["2:numerator", "2:performance-met"])
        self.assertEqual(extract["codes"][0]["usedIn"], ["2:numerator"])  # input untouched


class ParserTests(unittest.TestCase):
    def test_blocks_and_codes(self):
        blocks = compare.parse_blocks(PLAIN_052_P3)
        self.assertEqual(
            [(b["label"], b["codes"]) for b in blocks],
            [("denominator-exception", ["M1215"]), ("denominator-exception", ["M1213"]),
             ("performance-not-met", ["M1216"])],
        )
        self.assertEqual(compare.review_flags({3: PLAIN_052_P3}), [])

    def test_broken_blocks_are_flagged(self):
        flags = compare.review_flags({3: DOCLING_052_P3})
        self.assertEqual(len(flags), 3)  # two empty exceptions, one Not Met with three codes
        self.assertTrue(any("3 codes" in f for f in flags))
        self.assertTrue(any("0 codes" in f for f in flags))

    def test_exclusion_block_collects_all_codes_to_next_heading(self):
        text = "DENOMINATOR EXCLUSIONS:\nDied: M1384\nOR\nDementia: M1474\nNUMERATOR (CRITERIA 1):\nx M1999"
        (block,) = compare.parse_blocks(text)
        self.assertEqual(block["codes"], ["M1384", "M1474"])

    def test_score_parser_precision_recall(self):
        result = compare.score_parser({3: PLAIN_052_P3}, CODES_052)
        self.assertEqual((result["hit"], result["pred"], result["truth"]), (3, 3, 3))
        bad = compare.score_parser({3: DOCLING_052_P3}, CODES_052)
        self.assertEqual(bad["hit"], 1)
        self.assertIn(("M1215", "performance-not-met"), bad["extra"])


class ReadingOrderTests(unittest.TestCase):
    SENTENCES = ["First sentence here.", "Second sentence follows.", "Third one ends."]

    def test_in_order_across_line_breaks(self):
        text = "First sentence\nhere. Second  sentence follows.\nThird one ends."
        self.assertEqual(compare.reading_order(text, self.SENTENCES), (3, True))

    def test_interleaved_sentence_is_not_intact(self):
        text = "First sentence here. Second sentence JUNK follows. Third one ends."
        self.assertEqual(compare.reading_order(text, self.SENTENCES), (2, True))

    def test_swapped_order_detected(self):
        text = "Second sentence follows. First sentence here. Third one ends."
        self.assertEqual(compare.reading_order(text, self.SENTENCES), (3, False))


class SplitPageMarkersTests(unittest.TestCase):
    def test_pages_split_on_markers(self):
        md = "<!-- source: x -->\n\n<!-- page: 1 -->\n\nA\n\n<!-- page: 2 -->\n\nB\n"
        self.assertEqual(compare.split_page_markers(md), {1: "A", 2: "B"})


class CleanTests(unittest.TestCase):
    def test_markup_removed_but_trailing_asterisk_kept(self):
        self.assertEqual(compare.clean("**(M1215)** <u>OR</u> 99393*"), "(M1215) OR 99393*")


if __name__ == "__main__":
    unittest.main()
