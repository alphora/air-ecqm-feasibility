"""Read a specification PDF as plain text with page markers (pypdf; see docs/adr/0010).

The output is one text file per spec:

    <!-- source: 2026_Measure_052_MIPSCQM.pdf; engine: pypdf 7.3.1 -->
    <!-- image-only pages: 5, 7 -->

    <!-- page: 1 -->

    text of page 1 ...

The page markers are the same ones the Docling conversion used, so ``check_extract.py`` and
the template parser read both. The ``image-only pages`` line is written only when some page
has (almost) no text layer, for example a flow diagram. Those pages cannot be read from the
text and must be rendered and viewed (``scripts/render_page.py``).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

# A page with fewer extracted characters than this (whitespace collapsed) is "image-only".
# A flow-diagram page still carries the running footer (version, date, copyright, page number,
# about 115 characters), so the threshold sits above that and below the shortest real page.
DEFAULT_MIN_CHARS = 200

PAGE_MARKER_RE = re.compile(r"<!--\s*page:\s*(\d+)\s*-->")
IMAGE_ONLY_RE = re.compile(r"<!--\s*image-only pages:\s*([0-9,\s]*?)\s*-->")


def page_marker(page_no: int) -> str:
    return f"<!-- page: {page_no} -->"


def normalize_page_text(text: str | None) -> str:
    """Strip trailing spaces from each line and collapse runs of blank lines."""
    lines = [line.rstrip() for line in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def is_image_only(text: str, min_chars: int = DEFAULT_MIN_CHARS) -> bool:
    """True if ``text`` has fewer than ``min_chars`` characters once whitespace is collapsed."""
    return len(re.sub(r"\s+", " ", text).strip()) < min_chars


def extract_pages(reader: Any) -> list[str]:
    """Plain-mode text of every page. ``reader`` needs ``.pages``, each with ``extract_text()``.

    A page that pypdf cannot read gives empty text, so it is reported as image-only.
    """
    texts = []
    for page in reader.pages:
        try:
            texts.append(normalize_page_text(page.extract_text()))
        except Exception:  # damaged page: treat as having no text layer
            texts.append("")
    return texts


def render_text(source_name: str, engine: str, pages: Iterable[str],
                min_chars: int = DEFAULT_MIN_CHARS) -> str:
    """Join page texts with the header comments and page markers."""
    pages = list(pages)
    image_only = [n for n, text in enumerate(pages, 1) if is_image_only(text, min_chars)]
    parts = [f"<!-- source: {source_name}; engine: {engine} -->"]
    if image_only:
        parts[0] += "\n<!-- image-only pages: " + ", ".join(map(str, image_only)) + " -->"
    for n, text in enumerate(pages, 1):
        parts.append(f"{page_marker(n)}\n\n{text}" if text else page_marker(n))
    return "\n\n".join(parts) + "\n"


def convert_pdf(pdf: Path, min_chars: int = DEFAULT_MIN_CHARS,
                reader_factory: Callable[[str], Any] | None = None,
                version: str | None = None) -> str:
    """Read ``pdf`` with pypdf and return the text file content.

    ``reader_factory`` and ``version`` exist so tests can supply a fake reader.
    """
    if reader_factory is None:
        import pypdf

        reader_factory = pypdf.PdfReader
        version = version or pypdf.__version__
    reader = reader_factory(str(pdf))
    return render_text(Path(pdf).name, f"pypdf {version or 'unknown'}", extract_pages(reader), min_chars)


def image_only_pages(text: str) -> list[int]:
    """Page numbers listed in the ``image-only pages`` header comment (empty if absent)."""
    m = IMAGE_ONLY_RE.search(text)
    return [int(n) for n in re.findall(r"\d+", m.group(1))] if m else []


def split_pages(text: str) -> dict[int, str]:
    """Text by page number, split on the page markers. Text before the first marker is page 0."""
    parts = PAGE_MARKER_RE.split(text)
    pages = {0: parts[0]}
    for i in range(1, len(parts), 2):
        n = int(parts[i])
        pages[n] = pages.get(n, "") + parts[i + 1]
    return pages
