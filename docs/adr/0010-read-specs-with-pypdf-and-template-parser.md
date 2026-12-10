# ADR-0010: Read Specs with pypdf and a Template Parser

- **Status:** Accepted. The parser rules are tuned on five specs and must be run over the
  whole corpus before the full run (see Consequences).
- **Date:** 2026-12-10

## Context

[ADR-0009](0009-reading-specification-pdfs.md) chose Docling to turn spec PDFs into
Markdown, and made a PDF check of every criteria and code page mandatory, because Docling put
three Denominator Exception codes under Performance Not Met in measure 052. It asked for the
evidence to be re-examined: do the errors follow a pattern that can be detected
automatically, and is Docling worth its cost?

[`research/pdf-conversion/results.md`](../../research/pdf-conversion/results.md) measured
ten reader configurations on the five pilot specs (75 pages), scored against the extracts
that had been checked code by code against the PDF (394 codes, 465 labelled code uses). It
was measured on 2026-12-10 on a Mac (Apple silicon, CPU only).

| Tool | Code recall | Label accuracy | Time, 75 pages | Install | License |
| --- | --- | --- | --- | --- | --- |
| Docling 2.158.0 | 394/394 | 455/465 (97.8%) | about 180 s | 1.2 GB venv, about 0.5 GB models | MIT |
| Docling, table structure off | 394/394 | 458/465 (98.5%) | 136 s | same | MIT |
| pypdf 7.3.1 | 394/394 | 465/465 | 1.1 s | 2 MB, pure Python | BSD-3-Clause |
| pdfplumber 0.11.11 | 394/394 | 465/465 | 3.2 s | 43 MB | MIT |
| PyMuPDF 1.28.2 | 394/394 | 465/465 | 0.3 s | 54 MB | AGPL-3.0 |
| pymupdf4llm 2.2 | 394/394 | 465/465 | 9.8 s | 220 MB | AGPL-3.0 (PyMuPDF) |
| mutool (MuPDF) 1.28.5 | 394/394 | 465/465 | 0.3 s | Homebrew binary | AGPL-3.0 |

What the evidence shows:

- **Docling was the least accurate tool.** It copied every code, but put codes under the wrong
  population label on 7 pages, in all five specs. The pilot logged only 3 of them as
  discrepancies (052 p3, 398 p5, 503 p9); the other pages were fixed in the extract without a
  note, so the pilot understated the problem.
- **The cause is the layout.** The criteria pages list each label and its text as two
  borderless columns. Docling reads that as a table and can detach a label from its text.
  Turning table structure off did not fix it (052 p3, 398 p3 and 503 p6 and p8 stayed wrong).
- **Plain text from the text layer is enough.** pypdf, pdfplumber, PyMuPDF and mutool all
  scored 465/465 with no spurious codes. pypdf layout mode inserts spaces inside codes (for
  example `M     1214`) and must not be used.
- **A short rule detects the errors.** The template prints each population as a label,
  its text and a code. A parser that starts a block at each label and ends it at the next label
  or section heading, and flags any Performance Met, Performance Not Met or Denominator
  Exception block without exactly one code, assigned 181 of 181 code-label pairs correctly on
  pypdf text with no flags. On Docling text it flagged every wrong page (16 blocks on 7 pages)
  and no correct one.
- **Text is much cheaper than PDF pages.** The five specs are about 42,000 tokens as text
  (about 560 per page). Reading them as PDF pages through Claude Code costs an estimated
  225,000 to 300,000 tokens, 5 to 7 times more, paid again by every step that reads the PDF.
  For the roughly 2,500 pages of the 165 specs that is about 1.4 million tokens as text,
  against 8 to 10 million as PDF pages.
- **Claude Code's Read tool cannot render a PDF here.** It fails with "pdftoppm is not
  installed" (poppler). pypdfium2 renders a page to an image in about 2 seconds with no
  external program.
- **Licenses matter for sub-contractors.** PyMuPDF, pymupdf4llm and mutool are AGPL-3.0.
  They add no accuracy on this template.

## Decision

1. **Read specs with pypdf plain `extract_text()`** (BSD-3-Clause). Each spec becomes one text
   file with page markers (`<!-- page: N -->`), written to `inputs/specs-md/<name>.md`. The
   `.md` name and folder are kept to avoid churn, although the content is plain text. The
   header names the source PDF and the pypdf version. Layout mode is not used.
2. **A template parser assigns codes to population labels** deterministically, with no AI
   (`scripts/feasibility/template_parser.py`, run with `scripts/parse_spec.py`). It writes
   label blocks (label, page, codes) and flags blocks that break the template's invariants:
   a Performance Met, Performance Not Met or Denominator Exception block with other than one
   code, a label with no text, and a quality-data code under no label in a numerator
   section. The sub-agent that extracts a spec uses the parser output as its label and code
   skeleton.
3. **PDF verification is targeted.** The PDF is checked for flagged blocks, for image-only
   pages, and for a sampled spot check (one criteria page per spec). This replaces the
   blanket check of every criteria and code page in ADR-0009.
4. **`check_extract.py` compares the extract with the parser.** Each code's `usedIn` labels
   must match the label the parser finds for that code on the cited pages. A mismatch where the
   parser has no flag is an error ("extract disagrees with template parser"). Where the parser
   flagged a block on the page it is a warning, because the text itself is suspect.
5. **Image-only pages are found automatically and rendered.** A page with almost no text
   layer (fewer than 200 characters once whitespace is collapsed, configurable) is listed in
   the text file header (`<!-- image-only pages: 7, 8 -->`). `scripts/render_page.py` renders
   a page to a PNG with pypdfium2 (Apache-2.0 or BSD-3-Clause) so it can be viewed, because
   Claude Code's Read tool cannot render PDFs without poppler.
6. **Docling becomes an optional extra**, for PDFs outside the CMS template or scanned PDFs
   that need OCR. It is not installed by default: `uv sync --extra docling`, then
   `convert_specs.py --engine docling`. Its output is Markdown and is checked the way
   ADR-0009 describes.
7. **No AGPL tools** (PyMuPDF, pymupdf4llm, mutool) are used or added to the tool.
8. The earlier decisions that stay: extract once into `reports/work/<measure>-extract.json`,
   record the sources in the extract, and do not commit converted files
   ([ADR-0005](0005-source-documents-not-in-repo.md)).

## Alternatives Considered

- **Keep Docling and the blanket PDF check (ADR-0009).** It was the least accurate tool, its
  install is large and it takes minutes per spec. Its errors were found by hand, and only 3 of
  7 were logged.
- **pdfplumber as the default.** It scored the same and uses a different engine, which makes
  it a useful cross-check, but it is 20 times larger than pypdf and gives no advantage on this
  template. It remains the second choice.
- **PyMuPDF, pymupdf4llm or mutool.** Equal accuracy, but AGPL-3.0, which is a problem for
  anything handed to sub-contractors, and larger or not available on Windows by default.
- **Claude Code's built-in PDF reading only.** About 5 to 7 times the token cost of text,
  repeated in every step, and it does not work here without poppler.
- **Trust the text without a parser.** It would be accurate on the pilot specs, but nothing
  would catch a different layout in another spec. The parser's flags are how a wrong
  reading is noticed instead of trusted.

## Consequences

- The default install is small (the virtual environment dropped from about 1.2 GB to about
  55 MB), `uv sync` takes seconds, and converting a spec takes well under a second. There is
  no model download.
- Extraction reads about 560 tokens per page instead of reading PDF pages, and the PDF is
  read only for flagged blocks, image-only pages (typically 4 to 6 per spec, the flow
  diagrams) and one sampled page.
- **Not yet validated.** The parser's rules were tuned on five specs; one false positive (a
  sample calculation line ending in "Performance Not Met") was fixed along the way. The "one
  code per block" invariant held on all five, but is not proven for the other 160. Before the
  full run, run `parse_spec.py` across all of about 165 specs and review every flag, then
  adjust the rules if needed.
- Plain text cannot catch a wrong glyph or a label drawn as an image in the PDF itself, and
  the sampled spot check is the only guard. Image-only pages are not read by any tool:
  they are viewed.
- Scanned PDFs have no text layer, so every page would be reported as image-only. Those
  need the optional Docling extra (with OCR) or another reader.
- Windows has not been tested. pypdf and pypdfium2 ship wheels for it, and the code uses
  `pathlib`, but the first Windows run should be checked.
- The extraction brief, `check_extract.py` and the docs change to match. Existing extracts
  were checked against the PDF and still pass `check_extract.py` with 0 errors against the
  pypdf text.
