"""Render one PDF page to a PNG image (pypdfium2) so it can be viewed (see docs/adr/0010).

Usage:
    uv run python scripts/render_page.py <pdf> <page> [--out DIR] [--scale 2]

<page> counts from 1, like the page markers in the spec text. The PNG goes to .cache/pages/
by default and its path is printed; view it with the Read tool. Claude Code's Read tool
cannot render PDFs without poppler, which is why this script exists. Use it for image-only
pages (flow diagrams) and for blocks that parse_spec.py flags.
"""

from __future__ import annotations

import argparse
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility import REPO_ROOT  # noqa: E402

DEFAULT_OUT_DIR = REPO_ROOT / ".cache" / "pages"
DEFAULT_SCALE = 2.0  # 1.0 is 72 dpi; 2.0 is readable without making a huge image


def output_path(pdf: Path, page: int, out_dir: Path) -> Path:
    """Where the PNG for ``page`` of ``pdf`` goes.

    pdf                              page  out_dir                      result
    /home/u/inputs/specs/X.pdf       3     /home/u/repo/.cache/pages    /home/u/repo/.cache/pages/X-p3.png
    C:\\Users\\u\\inputs\\specs\\X.pdf   3     C:\\Users\\u\\repo\\.cache\\pages  C:\\Users\\u\\repo\\.cache\\pages\\X-p3.png
    C:/Users/u/inputs/specs/X.pdf    3     C:/Users/u/repo/.cache/pages same as the backslash case
    """
    return out_dir / f"{pdf.stem}-p{page}.png"


def encode_png(width: int, height: int, channels: int, pixels: bytes, stride: int) -> bytes:
    """Encode 8-bit RGB (channels=3) or RGBA (channels=4) rows as a PNG without Pillow."""
    color_type = {3: 2, 4: 6}[channels]
    row = width * channels
    raw = b"".join(b"\x00" + pixels[y * stride:y * stride + row] for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def render_page(pdf: Path, page: int, out: Path, scale: float = DEFAULT_SCALE) -> Path:
    """Render 1-based ``page`` of ``pdf`` to the PNG file ``out``."""
    import pypdfium2 as pdfium

    document = pdfium.PdfDocument(str(pdf))
    try:
        if not 1 <= page <= len(document):
            raise ValueError(f"page {page} is out of range (the PDF has {len(document)} pages)")
        bitmap = document[page - 1].render(scale=scale, rev_byteorder=True)  # RGB order
        png = encode_png(bitmap.width, bitmap.height, bitmap.n_channels, bytes(bitmap.buffer),
                         bitmap.stride)
    finally:
        document.close()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(png)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render one PDF page to a PNG.")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("page", type=int, help="page number, counting from 1")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT_DIR, help="output folder")
    parser.add_argument("--scale", type=float, default=DEFAULT_SCALE, help="1.0 = 72 dpi")
    args = parser.parse_args(argv)
    if not args.pdf.is_file():
        print(f"not a file: {args.pdf}", file=sys.stderr)
        return 2
    try:
        path = render_page(args.pdf, args.page, output_path(args.pdf, args.page, args.out), args.scale)
    except Exception as e:
        print(f"cannot render page {args.page} of {args.pdf.name}: {e}", file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
