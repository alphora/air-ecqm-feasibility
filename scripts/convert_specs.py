"""Convert specification PDFs to Markdown with Docling (see docs/adr/0009).

Usage:
    uv run python scripts/convert_specs.py [--force] [PDF ...]

With no PDF arguments, converts every inputs/specs/*.pdf. Output goes to
inputs/specs-md/<same name>.md, one section per page, each starting with a marker:

    <!-- page: 3 -->

so extraction can cite page numbers. Existing outputs are skipped unless --force.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from feasibility import REPO_ROOT  # noqa: E402

SPECS_DIR = REPO_ROOT / "inputs" / "specs"
SPECS_MD_DIR = REPO_ROOT / "inputs" / "specs-md"


def page_marker(page_no: int) -> str:
    return f"<!-- page: {page_no} -->"


def output_path(pdf: Path, out_dir: Path) -> Path:
    return out_dir / pdf.with_suffix(".md").name


def to_markdown(document) -> str:
    """Join per-page Markdown with page markers. `document` is a DoclingDocument."""
    parts = [f"<!-- source: {document.name} -->"]
    for page_no in sorted(document.pages):
        body = document.export_to_markdown(page_no=page_no).strip()
        parts.append(f"{page_marker(page_no)}\n\n{body}" if body else page_marker(page_no))
    return "\n\n".join(parts) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Convert spec PDFs to Markdown with Docling.")
    parser.add_argument("pdfs", nargs="*", type=Path)
    parser.add_argument("--force", action="store_true", help="overwrite existing Markdown")
    args = parser.parse_args(argv)

    pdfs = args.pdfs or sorted(SPECS_DIR.glob("*.pdf"))
    if not pdfs:
        print(f"No PDFs found in {SPECS_DIR}", file=sys.stderr)
        return 2

    from docling.document_converter import DocumentConverter  # slow import; only when needed

    SPECS_MD_DIR.mkdir(parents=True, exist_ok=True)
    converter = DocumentConverter()
    failed = 0
    for pdf in pdfs:
        out = output_path(pdf, SPECS_MD_DIR)
        if out.exists() and not args.force:
            print(f"skip  {pdf.name} (exists)")
            continue
        start = time.monotonic()
        try:
            result = converter.convert(pdf)
        except Exception as e:  # report and continue with the rest
            print(f"FAIL  {pdf.name}: {e}", file=sys.stderr)
            failed += 1
            continue
        out.write_text(to_markdown(result.document), encoding="utf-8", newline="\n")
        pages = len(result.document.pages)
        print(f"ok    {pdf.name} -> {out.name} ({pages} pages, {time.monotonic() - start:.0f}s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
