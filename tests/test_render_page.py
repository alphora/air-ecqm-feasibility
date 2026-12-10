import contextlib
import io
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path, PurePosixPath, PureWindowsPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import render_page  # noqa: E402
from helpers import make_text_pdf  # noqa: E402

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def decode_png(data: bytes):
    """(width, height, color type, rows) of a PNG made by encode_png; checks every CRC."""
    assert data.startswith(PNG_SIGNATURE)
    pos, chunks = len(PNG_SIGNATURE), {}
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind, body = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])
        assert crc == zlib.crc32(kind + body) & 0xFFFFFFFF, kind
        chunks[kind] = chunks.get(kind, b"") + body
        pos += 12 + length
    width, height, depth, color = struct.unpack(">IIBB", chunks[b"IHDR"][:10])
    channels = {2: 3, 6: 4}[color]
    raw = zlib.decompress(chunks[b"IDAT"])
    size = width * channels + 1
    rows = [raw[y * size + 1:(y + 1) * size] for y in range(height)]
    assert all(raw[y * size] == 0 for y in range(height))
    return width, height, color, rows


class OutputPathTests(unittest.TestCase):
    # pdf                                  page  out_dir                        expected
    # /home/u/repo/inputs/specs/X.pdf      3     /home/u/repo/.cache/pages      /home/u/repo/.cache/pages/X-p3.png
    # C:\Users\u\repo\inputs\specs\X.pdf   3     C:\Users\u\repo\.cache\pages   C:\Users\u\repo\.cache\pages\X-p3.png
    # C:/Users/u/repo/inputs/specs/X.pdf   3     C:/Users/u/repo/.cache/pages   same as the backslash case
    def test_posix(self):
        out = render_page.output_path(PurePosixPath("/home/u/repo/inputs/specs/X.pdf"), 3,
                                      PurePosixPath("/home/u/repo/.cache/pages"))
        self.assertEqual(out, PurePosixPath("/home/u/repo/.cache/pages/X-p3.png"))

    def test_windows_backslash(self):
        out = render_page.output_path(PureWindowsPath(r"C:\Users\u\repo\inputs\specs\X.pdf"), 3,
                                      PureWindowsPath(r"C:\Users\u\repo\.cache\pages"))
        self.assertEqual(str(out), r"C:\Users\u\repo\.cache\pages\X-p3.png")

    def test_windows_forward_slash_matches_backslash(self):
        forward = render_page.output_path(PureWindowsPath("C:/Users/u/repo/inputs/specs/X.pdf"), 3,
                                          PureWindowsPath("C:/Users/u/repo/.cache/pages"))
        backslash = render_page.output_path(PureWindowsPath(r"C:\Users\u\repo\inputs\specs\X.pdf"), 3,
                                            PureWindowsPath(r"C:\Users\u\repo\.cache\pages"))
        self.assertEqual(forward, backslash)

    def test_stem_keeps_inner_dots(self):
        out = render_page.output_path(PurePosixPath("/a/spec.v2.pdf"), 12, PurePosixPath("/o"))
        self.assertEqual(out, PurePosixPath("/o/spec.v2-p12.png"))

    def test_default_folder_is_cache_pages_under_repo(self):
        self.assertEqual(render_page.DEFAULT_OUT_DIR.parts[-2:], (".cache", "pages"))


class EncodePngTests(unittest.TestCase):
    def test_rgb_round_trip(self):
        pixels = bytes([255, 0, 0, 0, 255, 0, 0, 0, 255, 9, 9, 9])  # 2x2
        width, height, color, rows = decode_png(render_page.encode_png(2, 2, 3, pixels, 6))
        self.assertEqual((width, height, color), (2, 2, 2))
        self.assertEqual(rows, [pixels[:6], pixels[6:]])

    def test_stride_padding_is_dropped(self):
        pixels = b"\x01\x02\x03" + b"\xff" * 5 + b"\x04\x05\x06" + b"\xff" * 5  # 1x2, stride 8
        _, _, _, rows = decode_png(render_page.encode_png(1, 2, 3, pixels, 8))
        self.assertEqual(rows, [b"\x01\x02\x03", b"\x04\x05\x06"])

    def test_rgba(self):
        _, _, color, rows = decode_png(render_page.encode_png(1, 1, 4, b"\x01\x02\x03\x04", 4))
        self.assertEqual((color, rows), (6, [b"\x01\x02\x03\x04"]))


class RenderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.pdf = self.dir / "tiny.pdf"
        self.pdf.write_bytes(make_text_pdf(["Hello (M1234)", "Second page"]))

    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = render_page.main([str(a) for a in argv])
        return code, out.getvalue().strip(), err.getvalue()

    def render_or_skip(self, page=1):
        try:
            return render_page.render_page(self.pdf, page, self.dir / "o" / "p.png")
        except Exception as e:  # pypdfium2 cannot render here (for example no native library)
            self.skipTest(f"pypdfium2 cannot render the test PDF: {e}")

    def test_render_writes_png_of_expected_size(self):
        out = self.render_or_skip()
        width, height, _, rows = decode_png(out.read_bytes())
        self.assertEqual((width, height), (1224, 1584))  # 612x792 points at scale 2
        self.assertTrue(any(row.count(b"\xff") < len(row) for row in rows))  # text was drawn

    def test_scale(self):
        self.render_or_skip()
        out = render_page.render_page(self.pdf, 2, self.dir / "s.png", scale=1.0)
        self.assertEqual(decode_png(out.read_bytes())[:2], (612, 792))

    def test_cli_prints_path_and_uses_out_dir(self):
        self.render_or_skip()
        code, out, _ = self.run_main(self.pdf, 2, "--out", self.dir / "pages")
        self.assertEqual(code, 0)
        self.assertEqual(Path(out), self.dir / "pages" / "tiny-p2.png")
        self.assertTrue(Path(out).is_file())

    def test_cli_page_out_of_range(self):
        self.render_or_skip()
        for page in (0, 3):
            with self.subTest(page=page):
                code, _, err = self.run_main(self.pdf, page, "--out", self.dir / "pages")
                self.assertEqual(code, 1)
                self.assertIn("out of range", err)

    def test_cli_missing_pdf(self):
        code, _, err = self.run_main(self.dir / "nope.pdf", 1)
        self.assertEqual(code, 2)
        self.assertIn("not a file", err)


if __name__ == "__main__":
    unittest.main()
