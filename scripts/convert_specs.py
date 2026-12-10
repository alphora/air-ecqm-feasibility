"""Read specification PDFs into text files with page markers (see docs/adr/0010).

Usage:
    uv run python scripts/convert_specs.py [--engine pypdf|docling] [--force] [PDF ...]

With no PDF arguments, converts every inputs/specs/*.pdf. Output goes to
inputs/specs-md/<same name>.md, one section per page, each starting with a marker:

    <!-- page: 3 -->

so extraction can cite page numbers. Existing outputs are skipped unless --force.

The default engine is pypdf: the files hold plain text (not Markdown) despite the ``.md``
name, which is kept so existing paths keep working. The header lists image-only pages
(no text layer), which must be viewed with scripts/render_page.py.

``--engine docling`` writes Markdown instead. Docling is an optional extra (large install,
for PDFs outside the CMS template or scanned PDFs): ``uv sync --extra docling``.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility import REPO_ROOT  # noqa: E402
from feasibility.spec_text import DEFAULT_MIN_CHARS, convert_pdf, page_marker  # noqa: E402

SPECS_DIR = REPO_ROOT / "inputs" / "specs"
SPECS_MD_DIR = REPO_ROOT / "inputs" / "specs-md"

ENGINES = ("pypdf", "docling")
DOCLING_MISSING = (
    "Docling is not installed (it is an optional extra). Install it with "
    "'uv sync --extra docling', or run with 'uv run --extra docling python "
    "scripts/convert_specs.py --engine docling'. The default engine is pypdf."
)


def output_path(pdf: Path, out_dir: Path) -> Path:
    return out_dir / pdf.with_suffix(".md").name


def docling_available() -> bool:
    return importlib.util.find_spec("docling") is not None


def to_markdown(document) -> str:
    """Join per-page Markdown with page markers. `document` is a DoclingDocument."""
    parts = [f"<!-- source: {document.name} -->"]
    for page_no in sorted(document.pages):
        body = document.export_to_markdown(page_no=page_no).strip()
        parts.append(f"{page_marker(page_no)}\n\n{body}" if body else page_marker(page_no))
    return "\n\n".join(parts) + "\n"


def _docling_reader():
    """Return pdf -> (text, page count) using Docling (slow import; only when needed)."""
    from docling.document_converter import DocumentConverter

    converter = DocumentConverter()

    def read(pdf: Path) -> tuple[str, int]:
        document = converter.convert(pdf).document
        return to_markdown(document), len(document.pages)

    return read


def _pypdf_reader(min_chars: int):
    def read(pdf: Path) -> tuple[str, int]:
        text = convert_pdf(pdf, min_chars)
        return text, text.count("<!-- page:")

    return read


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read spec PDFs into text files with page markers.")
    parser.add_argument("pdfs", nargs="*", type=Path)
    parser.add_argument("--engine", choices=ENGINES, default="pypdf",
                        help="pypdf (default, plain text) or docling (optional extra, Markdown)")
    parser.add_argument("--force", action="store_true", help="overwrite existing output")
    parser.add_argument("--min-chars", type=int, default=DEFAULT_MIN_CHARS,
                        help="pypdf only: pages with fewer characters are listed as image-only "
                             f"(default {DEFAULT_MIN_CHARS})")
    args = parser.parse_args(argv)

    if args.engine == "docling" and not docling_available():
        print(DOCLING_MISSING, file=sys.stderr)
        return 2

    pdfs = args.pdfs or sorted(SPECS_DIR.glob("*.pdf"))
    if not pdfs:
        print(f"No PDFs found in {SPECS_DIR}", file=sys.stderr)
        return 2

    SPECS_MD_DIR.mkdir(parents=True, exist_ok=True)
    read = _docling_reader() if args.engine == "docling" else _pypdf_reader(args.min_chars)
    failed = 0
    for pdf in pdfs:
        out = output_path(pdf, SPECS_MD_DIR)
        if out.exists() and not args.force:
            print(f"skip  {pdf.name} (exists)")
            continue
        start = time.monotonic()
        try:
            text, pages = read(pdf)
        except Exception as e:  # report and continue with the rest
            print(f"FAIL  {pdf.name}: {e}", file=sys.stderr)
            failed += 1
            continue
        out.write_text(text, encoding="utf-8", newline="\n")
        print(f"ok    {pdf.name} -> {out.name} ({pages} pages, {time.monotonic() - start:.1f}s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
