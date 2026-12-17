import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import check_extract as ce  # noqa: E402
from feasibility.report import load_json  # noqa: E402

SCHEMA = load_json(ce.SCHEMA_PATH)

MARKDOWN = """front matter
<!-- page: 1 -->
Cover page
<!-- page: 2 -->
Denominator: J44.9 or 99213
Numerator: G9999 or 4000F
<!-- page: 3 -->
Other text
"""


def make_extract(**overrides) -> dict:
    extract = {
        "measure": {"number": "001", "title": "T"},
        "source": {
            "specFile": "spec.pdf",
            "markdownFile": "spec.md",
            "readFrom": "markdown+pdf",
            "pdfPagesChecked": [2],
        },
        "submissionCriteria": [
            {
                "id": "1",
                "populations": [
                    {"type": "denominator", "text": "d", "pages": [2], "codeIds": ["K001", "K002"]},
                    {"type": "numerator", "text": "n", "pages": [2], "codeIds": ["K003", "K004"]},
                ],
            }
        ],
        "codes": [
            {"id": "K001", "codeSystem": "ICD-10-CM", "code": "J44.9", "pages": [2], "pdfVerified": True},
            {"id": "K002", "codeSystem": "CPT", "code": "99213", "pages": [2], "pdfVerified": True},
            {"id": "K003", "codeSystem": "HCPCS", "code": "G9999", "pages": [2],
             "qualityDataCode": True, "pdfVerified": True},
            {"id": "K004", "codeSystem": "CPT II", "code": "4000F", "pages": [2],
             "qualityDataCode": True, "pdfVerified": True},
        ],
    }
    extract.update(overrides)
    return extract


class TempRepoCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        md_dir = self.root.joinpath(*ce.SPECS_MD_DIR)
        md_dir.mkdir(parents=True)
        (md_dir / "spec.md").write_text(MARKDOWN, encoding="utf-8")
        self.work = self.root / "reports" / "work"
        self.work.mkdir(parents=True)

    def write(self, extract, name="001-extract.json") -> Path:
        path = self.work / name
        path.write_text(json.dumps(extract, indent=2), encoding="utf-8")
        return path

    def check(self, extract, stem="001-extract"):
        return ce.check_extract(extract, SCHEMA, stem, self.root)

    def run_main(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = ce.main([*map(str, args), "--root", str(self.root)])
        return code, out.getvalue()

    def assertAny(self, items, text):
        self.assertTrue(any(text in i for i in items), f"{text!r} not in {items}")


class ErrorTests(TempRepoCase):
    def test_valid_has_no_errors_or_warnings(self):
        self.assertEqual(self.check(make_extract()), ([], []))

    def test_schema_error_has_path(self):
        extract = make_extract()
        extract["codes"][0]["id"] = "bad"
        errors, _ = self.check(extract)
        self.assertAny(errors, "$.codes[0].id")

    def test_code_id_may_exceed_three_digits(self):
        """ADR-0016: specs with more than 999 codes use K1000 and up."""
        extract = make_extract()
        extract["codes"][3]["id"] = "K1000"
        extract["submissionCriteria"][0]["populations"][1]["codeIds"] = ["K003", "K1000"]
        self.assertEqual(self.check(extract), ([], []))

    def test_code_id_under_three_digits_is_an_error(self):
        extract = make_extract()
        extract["codes"][0]["id"] = "K01"
        errors, _ = self.check(extract)
        self.assertAny(errors, "$.codes[0].id")

    def test_number_mismatch(self):
        errors, _ = self.check(make_extract(), stem="002-extract")
        self.assertAny(errors, "does not match file name")

    def test_duplicate_code_ids(self):
        extract = make_extract()
        extract["codes"][1]["id"] = "K001"
        errors, _ = self.check(extract)
        self.assertAny(errors, "duplicate code id K001")

    def test_unknown_code_id_in_population_and_data_element(self):
        extract = make_extract()
        extract["submissionCriteria"][0]["populations"][0]["codeIds"].append("K999")
        extract["dataElements"] = [{"name": "x", "pages": [2], "codeIds": ["K888"]}]
        errors, _ = self.check(extract)
        self.assertAny(errors, "populations[0].codeIds: unknown code id K999")
        self.assertAny(errors, "dataElements[0].codeIds: unknown code id K888")

    def test_quality_data_code_required(self):
        for code in ("G8123", "G9123", "M1234", "4000F"):
            with self.subTest(code=code):
                extract = make_extract()
                extract["codes"][0].update(code=code, codeSystem="HCPCS")
                errors, _ = self.check(extract)
                self.assertAny(errors, "qualityDataCode")

    def test_quality_data_code_false_is_error(self):
        extract = make_extract()
        extract["codes"][2]["qualityDataCode"] = False
        errors, _ = self.check(extract)
        self.assertAny(errors, "qualityDataCode")

    def test_billing_g_codes_not_errors(self):
        for code in ("G0402", "G1234", "G7999"):
            with self.subTest(code=code):
                extract = make_extract()
                extract["codes"][0].update(code=code, codeSystem="HCPCS")
                errors, warnings = self.check(extract)
                self.assertFalse(any("qualityDataCode" in e for e in errors))
                self.assertFalse(any("billable" in w for w in warnings))

    def test_billing_g_code_flagged_true_warns(self):
        extract = make_extract()
        extract["codes"][0].update(code="G0438", codeSystem="HCPCS", qualityDataCode=True)
        errors, warnings = self.check(extract)
        self.assertEqual([e for e in errors if "G0438" in e], [])
        self.assertAny(warnings, "G0438: G-code outside G8000-G9999 flagged as quality-data code")

    def test_non_quality_codes_not_flagged(self):
        extract = make_extract()
        extract["codes"][0]["code"] = "G12"  # not G + 4 digits
        errors, _ = self.check(extract)
        self.assertEqual(errors, [])

    def test_pdf_without_pages_checked(self):
        for pages in (None, []):
            with self.subTest(pages=pages):
                extract = make_extract()
                del extract["source"]["pdfPagesChecked"]
                if pages is not None:
                    extract["source"]["pdfPagesChecked"] = pages
                errors, _ = self.check(extract)
                self.assertTrue(errors)

    def test_markdown_only_needs_no_pdf_pages(self):
        extract = make_extract()
        extract["source"]["readFrom"] = "markdown"
        del extract["source"]["pdfPagesChecked"]
        self.assertEqual(self.check(extract)[0], [])

    def test_page_beyond_last_marker(self):
        extract = make_extract()
        extract["codes"][0]["pages"] = [2, 9]
        errors, _ = self.check(extract)
        self.assertAny(errors, "page 9 is beyond")


class WarningTests(TempRepoCase):
    def test_uncovered_tokens_by_type(self):
        extract = make_extract()
        extract["codes"] = extract["codes"][:1]  # drop 99213, G9999, 4000F
        extract["submissionCriteria"][0]["populations"][1]["codeIds"] = []
        extract["submissionCriteria"][0]["populations"][0]["codeIds"] = ["K001"]
        _, warnings = self.check(extract)
        for token in ("99213", "G9999", "4000F"):
            self.assertAny(warnings, f"page 2: code-like token '{token}'")
        self.assertFalse(any("J44.9" in w for w in warnings))

    def test_tokens_outside_cited_pages_ignored(self):
        md = self.root.joinpath(*ce.SPECS_MD_DIR, "spec.md")
        md.write_text(MARKDOWN + "<!-- page: 4 -->\nM1234\n", encoding="utf-8")
        _, warnings = self.check(make_extract())
        self.assertFalse(any("M1234" in w for w in warnings))

    def test_urls_doi_and_copyright_ignored(self):
        md = self.root.joinpath(*ce.SPECS_MD_DIR, "spec.md")
        md.write_text(
            MARKDOWN.replace(
                "Other text",
                "doi: 10.7326/0003-4819-155-3-201108020-00008.\n"
                "see https://x.org/G1234/07826 now\n"
                "Copyright 2025 G5678 all\n"
                "year 2025 and 07826-5",
            ),
            encoding="utf-8",
        )
        extract = make_extract()
        extract["codes"][0]["pages"] = [2, 3]
        _, warnings = self.check(extract)
        self.assertEqual(warnings, [])

    def test_html_escaped_text_is_unescaped(self):
        self.assertEqual(ce.code_tokens("a &lt; G1234 &amp; x"), {"G1234"})

    # ADR-0010: a PDF check is required only on parser-flagged and image-only pages, so
    # "not pdfVerified" is reported only for codes on those pages (or when there's no text).
    def test_not_pdf_verified_on_unflagged_page_is_not_reported(self):
        parse = ce.parse_spec_text("<!-- page: 1 -->\nCover\n<!-- page: 2 -->\nDenominator: J44.9\n")
        self.assertEqual(parse.flags, [])
        self.assertEqual(ce.unverified_warnings([{"id": "K001", "code": "J44.9", "pages": [2]}], parse), [])

    def test_not_pdf_verified_on_image_only_page_is_reported(self):
        md = self.root.joinpath(*ce.SPECS_MD_DIR) / "spec.md"
        md.write_text("<!-- image-only pages: 2 -->\n" + MARKDOWN, encoding="utf-8")
        extract = make_extract()
        del extract["codes"][0]["pdfVerified"]
        _, warnings = self.check(extract)
        self.assertAny(warnings, "K001 J44.9 is not pdfVerified, and page(s) [2] need a PDF check")
        self.assertFalse(any("K002" in w and "pdfVerified" in w for w in warnings), warnings)

    def test_not_pdf_verified_on_flagged_page_is_reported(self):
        parse = ce.parse_spec_text(MARKDOWN)
        flag = type("Flag", (), {"page": 2})()
        flagged = type(parse)(**{**vars(parse), "flags": [flag]})
        codes = [{"id": "K001", "code": "J44.9", "pages": [2]},
                 {"id": "K002", "code": "99213", "pages": [3]}]
        warnings = ce.unverified_warnings(codes, flagged)
        self.assertEqual(len(warnings), 1)
        self.assertIn("K001 J44.9 is not pdfVerified", warnings[0])

    def test_not_pdf_verified_without_text_reports_all(self):
        codes = [{"id": "K001", "code": "J44.9", "pages": [2]},
                 {"id": "K002", "code": "99213", "pages": [3], "pdfVerified": True}]
        self.assertEqual(ce.unverified_warnings(codes, None),
                         ["$.codes[0]: K001 J44.9 is not pdfVerified"])

    def test_discrepancy_reported(self):
        extract = make_extract(discrepancies=[{"page": 2, "markdown": "m", "pdf": "p", "resolution": "r"}])
        _, warnings = self.check(extract)
        self.assertAny(warnings, "discrepancy (page 2): Markdown: m | PDF: p | resolution: r")

    def test_missing_markdown_is_warning_not_crash(self):
        extract = make_extract()
        extract["source"]["markdownFile"] = "nope.md"
        errors, warnings = self.check(extract)
        self.assertEqual(errors, [])
        self.assertAny(warnings, "Markdown file not found")

    def test_null_markdown_file(self):
        extract = make_extract()
        extract["source"]["markdownFile"] = None
        errors, warnings = self.check(extract)
        self.assertEqual(errors, [])
        self.assertAny(warnings, "no source.markdownFile")


class FixTests(TempRepoCase):
    def broken(self):
        extract = make_extract()
        del extract["codes"][2]["qualityDataCode"]
        del extract["codes"][3]["qualityDataCode"]
        return extract

    def test_apply_fixes_only_sets_flag(self):
        extract = self.broken()
        expected = copy.deepcopy(make_extract())
        changes = ce.apply_fixes(extract)
        self.assertEqual(len(changes), 2)
        self.assertEqual(extract, expected)

    def test_not_named_in_spec_flag_fixed_codesystem_unchanged(self):
        extract = make_extract()
        extract["codes"][2].update(code="M1441", codeSystem="Not named in spec", qualityDataCode=False)
        self.assertEqual(len(ce.apply_fixes(extract)), 1)
        self.assertIs(extract["codes"][2]["qualityDataCode"], True)
        self.assertEqual(extract["codes"][2]["codeSystem"], "Not named in spec")

    def test_fix_g8_g9_but_not_billing_g_codes(self):
        extract = make_extract()
        extract["codes"][0].update(code="G0402", codeSystem="HCPCS")
        extract["codes"][1].update(code="G8924", codeSystem="HCPCS")
        extract["codes"][2].update(code="G9001", codeSystem="HCPCS", qualityDataCode=False)
        changes = ce.apply_fixes(extract)
        self.assertEqual(len(changes), 2)
        self.assertNotIn("qualityDataCode", extract["codes"][0])
        self.assertIs(extract["codes"][1]["qualityDataCode"], True)
        self.assertIs(extract["codes"][2]["qualityDataCode"], True)

    def test_fix_does_not_unset_billing_g_code(self):
        extract = make_extract()
        extract["codes"][0].update(code="G0402", codeSystem="HCPCS", qualityDataCode=True)
        self.assertEqual(ce.apply_fixes(extract), [])
        self.assertIs(extract["codes"][0]["qualityDataCode"], True)

    def test_fix_writes_file_and_is_idempotent(self):
        path = self.write(self.broken())
        code, out = self.run_main("--fix", path)
        self.assertEqual(code, 0, out)
        self.assertIn("FIXED: K003 G9999", out)
        fixed = path.read_bytes()
        self.assertTrue(fixed.endswith(b"}\n"))
        self.assertEqual(json.loads(fixed), make_extract())
        self.assertEqual(fixed.decode(), json.dumps(json.loads(fixed), indent=2, ensure_ascii=False) + "\n")
        code, out = self.run_main("--fix", path)
        self.assertEqual(code, 0)
        self.assertNotIn("FIXED", out)
        self.assertEqual(path.read_bytes(), fixed)

    def test_without_fix_file_untouched(self):
        path = self.write(self.broken())
        before = path.read_bytes()
        code, _ = self.run_main(path)
        self.assertEqual(code, 1)
        self.assertEqual(path.read_bytes(), before)

    def test_fix_skips_schema_invalid(self):
        extract = self.broken()
        extract["measure"]["number"] = "x"
        path = self.write(extract)
        before = path.read_bytes()
        code, _ = self.run_main("--fix", path)
        self.assertEqual(code, 1)
        self.assertEqual(path.read_bytes(), before)

    def test_fix_preserves_non_ascii_and_key_order(self):
        extract = self.broken()
        extract["measure"]["title"] = "Caf\u00e9"
        path = self.write(extract)
        self.run_main("--fix", path)
        text = path.read_text(encoding="utf-8")
        self.assertIn("Caf\u00e9", text)
        self.assertEqual(list(json.loads(text)), list(extract))


class CliTests(TempRepoCase):
    def test_exit_zero_and_one(self):
        good = self.write(make_extract())
        self.assertEqual(self.run_main(good)[0], 0)
        bad = make_extract()
        bad["codes"][0]["id"] = "K002"
        path = self.write(bad, "002-extract.json")
        code, out = self.run_main(path)
        self.assertEqual(code, 1)
        self.assertIn("ERROR", out)

    def test_directory_input(self):
        self.write(make_extract())
        self.write(make_extract(), "other.json")  # ignored
        bad = make_extract()
        bad["measure"]["number"] = "002"
        self.write(bad, "003-extract.json")
        code, out = self.run_main(self.work)
        self.assertEqual(code, 1)
        self.assertIn("001-extract.json", out)
        self.assertIn("003-extract.json", out)
        self.assertNotIn("other.json", out)
        self.assertIn("2 file(s), 1 error(s)", out)

    def test_empty_directory_fails(self):
        self.assertEqual(self.run_main(self.work)[0], 1)

    def test_invalid_json_reported(self):
        path = self.work / "001-extract.json"
        path.write_text("{nope", encoding="utf-8")
        code, out = self.run_main(path)
        self.assertEqual(code, 1)
        self.assertIn("cannot read JSON", out)


LABELLED_MARKDOWN = """<!-- source: spec.pdf; engine: pypdf 7.3.1 -->

<!-- page: 1 -->
Cover page
<!-- page: 2 -->
DENOMINATOR EXCLUSIONS:
Patient died: M1458 or J44.9
NUMERATOR:
Performance Met: Good result documented (G9001)
OR
Denominator Exception: Medical reason (G9003)
OR
Performance Not Met: Result not documented (G9002)
"""


def labelled_extract(**overrides) -> dict:
    def code(n, value, used_in, **kw):
        return {"id": f"K00{n}", "codeSystem": "HCPCS", "code": value, "pages": [2],
                "qualityDataCode": True, "pdfVerified": True, "usedIn": used_in, **kw}

    extract = make_extract()
    extract["codes"] = [
        code(1, "G9001", ["1:performance-met"]),
        code(2, "G9002", ["1:performance-not-met"]),
        code(3, "G9003", ["1:denominator-exception"]),
        code(4, "M1458", ["1:denominator-exclusion (reference coding)"]),
    ]
    extract["submissionCriteria"][0]["populations"] = [
        {"type": "performance-met", "text": "t", "pages": [2], "codeIds": ["K001"]}]
    extract.update(overrides)
    return extract


class ParserAgreementTests(TempRepoCase):
    def setUp(self):
        super().setUp()
        self.md = self.root.joinpath(*ce.SPECS_MD_DIR, "spec.md")
        self.md.write_text(LABELLED_MARKDOWN, encoding="utf-8")

    def agreement(self, extract):
        errors, warnings = self.check(extract)
        return ([e for e in errors if "template parser" in e],
                [w for w in warnings if "template parser" in w])

    def test_agreeing_extract_is_clean(self):
        self.assertEqual(self.agreement(labelled_extract()), ([], []))
        self.assertEqual(self.check(labelled_extract())[0], [])

    def test_wrong_label_is_error_when_parser_block_not_flagged(self):
        extract = labelled_extract()
        extract["codes"][0]["usedIn"] = ["1:performance-not-met"]
        errors, warnings = self.agreement(extract)
        self.assertEqual(warnings, [])
        self.assertEqual(len(errors), 1)
        self.assertIn("K001 G9001", errors[0])
        self.assertIn("extract disagrees with template parser", errors[0])
        self.assertIn("['performance-not-met']", errors[0])
        self.assertIn("['performance-met']", errors[0])
        self.assertTrue(self.check(extract)[0])

    def test_wrong_label_is_warning_when_a_block_is_flagged(self):
        # The parser sees two codes in the Performance Met block, so its text is suspect.
        self.md.write_text(LABELLED_MARKDOWN.replace("(G9001)", "(G9001 and G9005)"), encoding="utf-8")
        extract = labelled_extract()
        extract["codes"][0]["usedIn"] = ["1:performance-not-met"]
        errors, warnings = self.agreement(extract)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("check the PDF", warnings[0])
        self.assertEqual(self.check(extract)[0], [])

    def test_flag_on_another_block_of_the_cited_page_downgrades_to_warning(self):
        self.md.write_text(LABELLED_MARKDOWN.replace("(G9003)", "(no code)"), encoding="utf-8")
        extract = labelled_extract()
        extract["codes"][0]["usedIn"] = ["1:performance-not-met"]
        errors, warnings = self.agreement(extract)
        self.assertEqual((len(errors), len(warnings)), (0, 1))

    def test_coarse_use_is_not_compared(self):
        extract = labelled_extract()
        extract["codes"][0]["usedIn"] = ["1:numerator"]
        extract["submissionCriteria"][0]["populations"] = [
            {"type": "numerator", "text": "t", "pages": [2], "codeIds": ["K001"]}]
        self.assertEqual(self.agreement(extract), ([], []))

    def test_population_code_ids_count_as_uses(self):
        extract = labelled_extract()
        extract["codes"][0]["usedIn"] = ["1:numerator"]
        extract["submissionCriteria"][0]["populations"] = [
            {"type": "performance-not-met", "text": "t", "pages": [2], "codeIds": ["K001"]}]
        errors, _ = self.agreement(extract)
        self.assertEqual(len(errors), 1)

    def test_code_the_parser_cannot_place_is_skipped(self):
        extract = labelled_extract()
        extract["codes"][0]["pages"] = [1]  # cited page has no such code
        extract["codes"][0]["usedIn"] = ["1:performance-not-met"]
        self.assertEqual(self.agreement(extract), ([], []))

    def test_extra_parser_label_is_not_a_disagreement(self):
        # The extract lists only one of the places the code appears.
        self.md.write_text(LABELLED_MARKDOWN + "OR\nPerformance Met: again (G9002)\n",
                           encoding="utf-8")
        self.assertEqual(self.agreement(labelled_extract()), ([], []))

    def test_use_label_table(self):
        cases = {
            "1:performance-met": "performance-met",
            "2:Performance-Not-Met": "performance-not-met",
            "1:denominator-exclusion (reference coding)": "denominator-exclusion",
            "1:denominator-exception": "denominator-exception",
            "1:numerator-exclusion": "numerator-exclusion",
            "1:numerator": None,
            "1:denominator": None,
            "performance-met": None,
            "1:performance-metric": None,
        }
        for used_in, expected in cases.items():
            with self.subTest(used_in=used_in):
                self.assertEqual(ce.use_label(used_in), expected)

    def test_old_docling_markdown_is_still_checked(self):
        # Docling-style page: labels listed without text, so the parser flags and only warns.
        self.md.write_text("<!-- page: 2 -->\n\nPerformance Not Met:\nPerformance Met:\n"
                           "G9001 text\nG9002 text\n", encoding="utf-8")
        errors, warnings = self.agreement(labelled_extract())
        self.assertEqual(errors, [])


class MarkdownPathTests(unittest.TestCase):
    # root                 markdownFile  result
    # /home/u/repo         spec.md       /home/u/repo/inputs/specs-md/spec.md
    # C:\Users\u\repo      spec.md       C:\Users\u\repo\inputs\specs-md\spec.md
    # C:/Users/u/repo      spec.md       C:\Users\u\repo\inputs\specs-md\spec.md
    def test_posix(self):
        got = ce.markdown_path(PurePosixPath("/home/u/repo"), "spec.md")
        self.assertEqual(got, PurePosixPath("/home/u/repo/inputs/specs-md/spec.md"))

    def test_windows_backslash(self):
        got = ce.markdown_path(PureWindowsPath(r"C:\Users\u\repo"), "spec.md")
        self.assertEqual(str(got), r"C:\Users\u\repo\inputs\specs-md\spec.md")

    def test_windows_forward_slash(self):
        got = ce.markdown_path(PureWindowsPath("C:/Users/u/repo"), "spec.md")
        self.assertEqual(str(got), r"C:\Users\u\repo\inputs\specs-md\spec.md")
        self.assertEqual(got, PureWindowsPath(r"C:\Users\u\repo\inputs\specs-md\spec.md"))


if __name__ == "__main__":
    unittest.main()
