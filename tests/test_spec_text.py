import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility import spec_text as st  # noqa: E402
from helpers import make_text_pdf  # noqa: E402

LONG = "Word " * 60  # 300 characters: a page with a text layer


class FakePage:
    def __init__(self, text=None, error=False):
        self._text, self._error = text, error

    def extract_text(self):
        if self._error:
            raise ValueError("damaged page")
        return self._text


class FakeReader:
    def __init__(self, texts):
        self.pages = [t if isinstance(t, FakePage) else FakePage(t) for t in texts]


class NormalizeTests(unittest.TestCase):
    def test_trailing_spaces_and_blank_runs(self):
        self.assertEqual(st.normalize_page_text(" \nA  \r\n\r\n\r\n\r\nB \n"), "A\n\nB")

    def test_none_is_empty(self):
        self.assertEqual(st.normalize_page_text(None), "")


class ImageOnlyTests(unittest.TestCase):
    def test_threshold(self):
        self.assertTrue(st.is_image_only(""))
        self.assertTrue(st.is_image_only("x" * 199))
        self.assertFalse(st.is_image_only("x" * 200))

    def test_whitespace_collapsed_before_counting(self):
        self.assertTrue(st.is_image_only("x" + " \n " * 300 + "y"))

    def test_custom_threshold(self):
        self.assertFalse(st.is_image_only("abcdef", min_chars=5))


class RenderTextTests(unittest.TestCase):
    def setUp(self):
        self.out = st.render_text("spec.pdf", "pypdf 1.2.3", [LONG, "footer only", LONG, ""])

    def test_header_has_source_and_engine(self):
        self.assertEqual(self.out.splitlines()[0], "<!-- source: spec.pdf; engine: pypdf 1.2.3 -->")

    def test_image_only_pages_listed(self):
        self.assertEqual(self.out.splitlines()[1], "<!-- image-only pages: 2, 4 -->")
        self.assertEqual(st.image_only_pages(self.out), [2, 4])

    def test_no_image_only_line_when_all_pages_have_text(self):
        out = st.render_text("s.pdf", "pypdf 1", [LONG, LONG])
        self.assertNotIn("image-only", out)
        self.assertEqual(st.image_only_pages(out), [])

    def test_markers_for_every_page_in_order(self):
        positions = [self.out.index(f"<!-- page: {n} -->") for n in (1, 2, 3, 4)]
        self.assertEqual(positions, sorted(positions))

    def test_page_text_follows_its_marker(self):
        pages = st.split_pages(self.out)
        self.assertEqual(pages[1].strip(), LONG.strip())
        self.assertEqual(pages[2].strip(), "footer only")
        self.assertEqual(pages[4].strip(), "")

    def test_text_before_first_marker_is_page_zero(self):
        self.assertIn("source: spec.pdf", st.split_pages(self.out)[0])

    def test_single_trailing_newline(self):
        self.assertTrue(self.out.endswith("\n"))
        self.assertFalse(self.out.endswith("\n\n"))

    def test_marker_format_matches_check_extract(self):
        import check_extract

        self.assertEqual(st.page_marker(3), "<!-- page: 3 -->")
        self.assertEqual(check_extract.split_pages(self.out)[3].strip(), LONG.strip())


class ConvertPdfTests(unittest.TestCase):
    def test_fake_reader(self):
        out = st.convert_pdf(Path("x/y/spec.pdf"), reader_factory=lambda p: FakeReader([LONG, None]),
                             version="9.9")
        self.assertIn("<!-- source: spec.pdf; engine: pypdf 9.9 -->", out)
        self.assertEqual(st.image_only_pages(out), [2])

    def test_reader_gets_string_path(self):
        seen = []
        st.convert_pdf(Path("a") / "spec.pdf", reader_factory=lambda p: seen.append(p) or FakeReader([]),
                       version="1")
        self.assertEqual(seen, [str(Path("a") / "spec.pdf")])

    def test_damaged_page_is_image_only(self):
        reader = FakeReader([FakePage(LONG), FakePage(error=True)])
        self.assertEqual(st.extract_pages(reader), [LONG.strip(), ""])
        out = st.render_text("s.pdf", "pypdf 1", st.extract_pages(reader))
        self.assertEqual(st.image_only_pages(out), [2])

    def test_threshold_is_configurable(self):
        out = st.convert_pdf(Path("s.pdf"), min_chars=3, reader_factory=lambda p: FakeReader(["abcd", "ab"]),
                             version="1")
        self.assertEqual(st.image_only_pages(out), [2])

    def test_real_pdf_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "t.pdf"
            pdf.write_bytes(make_text_pdf(["Performance Met: ok (M1234)", ""]))
            out = st.convert_pdf(pdf, min_chars=10)
        pages = st.split_pages(out)
        self.assertIn("Performance Met: ok (M1234)", pages[1])
        self.assertEqual(st.image_only_pages(out), [2])
        self.assertIn("engine: pypdf ", out)


if __name__ == "__main__":
    unittest.main()
