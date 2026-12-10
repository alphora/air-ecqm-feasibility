import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath, PureWindowsPath
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import convert_specs  # noqa: E402
from convert_specs import main, output_path, page_marker, to_markdown  # noqa: E402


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


if __name__ == "__main__":
    unittest.main()
