import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import convert_specs  # noqa: E402
from convert_specs import main, output_path, page_marker, to_markdown  # noqa: E402
from feasibility.spec_text import image_only_pages  # noqa: E402
from helpers import make_text_pdf  # noqa: E402


class FakeDocument:
    """Stands in for a DoclingDocument: .name, .pages (keyed by page no), export_to_markdown(page_no=)."""

    def __init__(self, name, texts):
        self.name = name
        self._texts = texts
        self.pages = {n: None for n in texts}

    def export_to_markdown(self, page_no):
        return self._texts[page_no]


class PageMarkerTests(unittest.TestCase):
    def test_marker_format(self):
        self.assertEqual(page_marker(3), "<!-- page: 3 -->")


class OutputPathTests(unittest.TestCase):
    # pdf                                                   out_dir                                  expected
    # /home/u/repo/inputs/specs/X.pdf                       /home/u/repo/inputs/specs-md             /home/u/repo/inputs/specs-md/X.md
    # C:\Users\u\repo\inputs\specs\X.pdf                    C:\Users\u\repo\inputs\specs-md          C:\Users\u\repo\inputs\specs-md\X.md
    # C:/Users/u/repo/inputs/specs/X.pdf                    C:/Users/u/repo/inputs/specs-md          same as backslash case (PureWindowsPath equality)
    NAME = "2026_Measure_052_MIPSCQM"

    def test_posix(self):
        out = output_path(
            PurePosixPath(f"/home/u/repo/inputs/specs/{self.NAME}.pdf"),
            PurePosixPath("/home/u/repo/inputs/specs-md"),
        )
        self.assertEqual(out, PurePosixPath(f"/home/u/repo/inputs/specs-md/{self.NAME}.md"))

    def test_windows_backslash(self):
        out = output_path(
            PureWindowsPath(f"C:\\Users\\u\\repo\\inputs\\specs\\{self.NAME}.pdf"),
            PureWindowsPath("C:\\Users\\u\\repo\\inputs\\specs-md"),
        )
        self.assertEqual(out, PureWindowsPath(f"C:\\Users\\u\\repo\\inputs\\specs-md\\{self.NAME}.md"))

    def test_windows_forward_slash_matches_backslash(self):
        backslash = output_path(
            PureWindowsPath(f"C:\\Users\\u\\repo\\inputs\\specs\\{self.NAME}.pdf"),
            PureWindowsPath("C:\\Users\\u\\repo\\inputs\\specs-md"),
        )
        forward = output_path(
            PureWindowsPath(f"C:/Users/u/repo/inputs/specs/{self.NAME}.pdf"),
            PureWindowsPath("C:/Users/u/repo/inputs/specs-md"),
        )
        self.assertEqual(forward, backslash)
        self.assertEqual(forward, PureWindowsPath(f"C:/Users/u/repo/inputs/specs-md/{self.NAME}.md"))

    def test_only_suffix_replaced_and_dir_kept(self):
        out = output_path(PurePosixPath("/a/b/spec.v2.pdf"), PurePosixPath("/out"))
        self.assertEqual(out, PurePosixPath("/out/spec.v2.md"))


class ToMarkdownTests(unittest.TestCase):
    def setUp(self):
        self.doc = FakeDocument("spec.pdf", {2: "text 2", 1: "text 1", 3: ""})
        self.out = to_markdown(self.doc)

    def test_starts_with_source_comment(self):
        self.assertTrue(self.out.startswith("<!-- source: spec.pdf -->"))

    def test_pages_in_ascending_order_with_markers(self):
        i1 = self.out.index(page_marker(1) + "\n\ntext 1")
        i2 = self.out.index(page_marker(2) + "\n\ntext 2")
        self.assertLess(i1, i2)
        self.assertLess(self.out.index("<!-- source"), i1)

    def test_empty_page_still_gets_marker(self):
        self.assertIn(page_marker(3), self.out)
        self.assertTrue(self.out.index(page_marker(2)) < self.out.index(page_marker(3)))
        self.assertTrue(self.out.endswith(page_marker(3) + "\n"))

    def test_ends_with_exactly_one_newline(self):
        self.assertTrue(self.out.endswith("\n"))
        self.assertFalse(self.out.endswith("\n\n"))


class MainNoPdfsTests(unittest.TestCase):
    def test_returns_2_without_importing_docling(self):
        already_loaded = "docling.document_converter" in sys.modules
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(
            convert_specs, "SPECS_DIR", Path(tmp)
        ), mock.patch("sys.stderr"):
            self.assertEqual(main([]), 2)
        if not already_loaded:
            self.assertNotIn("docling.document_converter", sys.modules)


class EngineTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.specs, self.md = self.dir / "specs", self.dir / "specs-md"
        self.specs.mkdir()
        self.pdf = self.specs / "2026_Measure_999_MIPSCQM.pdf"
        self.pdf.write_bytes(make_text_pdf(["Performance Met: ok (M1234)", ""]))
        for name, path in (("SPECS_DIR", self.specs), ("SPECS_MD_DIR", self.md)):
            patcher = mock.patch.object(convert_specs, name, path)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_default_engine_is_pypdf_and_writes_plain_text_with_markers(self):
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("ok    2026_Measure_999_MIPSCQM.pdf -> 2026_Measure_999_MIPSCQM.md (2 pages", out)
        text = (self.md / "2026_Measure_999_MIPSCQM.md").read_text(encoding="utf-8")
        self.assertIn("engine: pypdf ", text.splitlines()[0])
        self.assertIn("<!-- page: 1 -->\n\nPerformance Met: ok (M1234)", text)
        self.assertEqual(image_only_pages(text), [1, 2])  # both pages are under 200 characters

    def test_existing_output_skipped_unless_force(self):
        self.run_main()
        out_file = self.md / "2026_Measure_999_MIPSCQM.md"
        out_file.write_text("keep", encoding="utf-8")
        code, out, _ = self.run_main()
        self.assertIn("skip  2026_Measure_999_MIPSCQM.pdf", out)
        self.assertEqual(out_file.read_text(encoding="utf-8"), "keep")
        self.run_main("--force")
        self.assertIn("<!-- page: 1 -->", out_file.read_text(encoding="utf-8"))

    def test_explicit_pdf_argument(self):
        other = self.specs / "2026_Measure_888_MIPSCQM.pdf"
        other.write_bytes(make_text_pdf(["x"]))
        self.run_main(str(other))
        self.assertEqual([p.name for p in self.md.iterdir()], ["2026_Measure_888_MIPSCQM.md"])

    def test_unreadable_pdf_fails_but_continues(self):
        bad = self.specs / "2026_Measure_000_MIPSCQM.pdf"
        bad.write_bytes(b"not a pdf")
        code, out, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("FAIL  2026_Measure_000_MIPSCQM.pdf", err)
        self.assertTrue((self.md / "2026_Measure_999_MIPSCQM.md").is_file())

    def test_docling_missing_gives_clear_error(self):
        with mock.patch.object(convert_specs, "docling_available", return_value=False):
            code, out, err = self.run_main("--engine", "docling")
        self.assertEqual(code, 2)
        self.assertIn("uv sync --extra docling", err)
        self.assertIn("not installed", err)
        self.assertFalse(self.md.exists())

    def test_docling_engine_used_when_available(self):
        fake = mock.Mock(return_value=("<!-- source: d -->\n", 4))
        with mock.patch.object(convert_specs, "docling_available", return_value=True), \
                mock.patch.object(convert_specs, "_docling_reader", return_value=fake):
            code, out, _ = self.run_main("--engine", "docling")
        self.assertEqual(code, 0)
        fake.assert_called_once_with(self.pdf)
        self.assertEqual((self.md / "2026_Measure_999_MIPSCQM.md").read_text(encoding="utf-8"),
                         "<!-- source: d -->\n")

    def test_pypdf_does_not_need_docling(self):
        with mock.patch.object(convert_specs, "docling_available", return_value=False):
            self.assertEqual(self.run_main()[0], 0)

    def test_unknown_engine_rejected(self):
        with self.assertRaises(SystemExit) as raised, contextlib.redirect_stderr(io.StringIO()):
            main(["--engine", "poppler"])
        self.assertEqual(raised.exception.code, 2)

    def test_docling_available_reflects_installation(self):
        with mock.patch("importlib.util.find_spec", return_value=None):
            self.assertFalse(convert_specs.docling_available())
        with mock.patch("importlib.util.find_spec", return_value=object()):
            self.assertTrue(convert_specs.docling_available())


if __name__ == "__main__":
    unittest.main()
