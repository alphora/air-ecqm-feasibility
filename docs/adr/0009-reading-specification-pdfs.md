# ADR-0009: Reading Specification PDFs

- **Status:** Accepted. Docling's accuracy on code tables is being confirmed on the pilot
  measures (see Follow-up).
- **Date:** 2026-12-10

## Context

The measure specifications are only available as PDFs. Each contains narrative text,
population criteria and code lists, often laid out as tables. All of it must be read
accurately, and with page numbers, because every finding must cite its source
(see [`rubric/report-format.md`](../../rubric/report-format.md)).

The options differ in cost and accuracy:

- **Claude Code's built-in PDF reading.** Each page is read as text plus an image, so
  layout and tables are visible. It uses the most tokens per page, and every step that
  reads the PDF pays that cost again.
- **Plain text extraction** (e.g., `pdftotext`). Cheap, but tables and multi-column
  layouts often come out jumbled, and the code tables are what matters most here.
- **Conversion to Markdown with [Docling](https://github.com/docling-project/docling).**
  An open-source document converter that analyses page layout and keeps tables and
  headings as Markdown. The output is plain text, so it is much cheaper for the AI to
  read, and it can be checked by eye and compared between runs.

Each spec is used by several later steps: VSAC checks, assessment and review.

## Decision

1. **Convert every spec PDF to Markdown with Docling** before assessment:
   `inputs/specs/<name>.pdf` → `inputs/specs-md/<name>.md`. Page numbers are kept in the
   Markdown so findings can cite them.
2. **Extract once.** An extraction step reads the Markdown and writes
   `reports/work/<measure>-extract.json`. It contains the measure details, the
   populations, and every data element and code with its page number. All later steps
   work from the extract file.
3. **Check criteria and code pages against the PDF.** For every page with population
   criteria or codes, extraction reads the PDF page too and reports any difference. The
   PDF wins. Two things are checked: the codes themselves, and **which population label
   each code sits under**. On the pilot, Docling copied every code correctly in measure
   052, but dropped three "Denominator Exception" labels on page 3. That put M1213,
   M1215 and M1217 under "Performance Not Met", which would have changed the measure
   logic. Image-only pages (e.g., flow diagrams) are rendered and viewed.
4. **The extract records its sources** (the Markdown file, plus any PDF pages checked),
   so results can be traced.
5. **Converted Markdown files are not committed.** They are a copy of the specification
   content, so [ADR-0005](0005-source-documents-not-in-repo.md) applies.

## Alternatives Considered

- **Claude Code's built-in PDF reading only, no conversion.** Simpler, with no
  dependency. This was the first approach, chosen when the tool had to run with no
  installs. It costs much more per measure at 134 measures, and it gives no plain-text
  version of the spec to check or compare. It stays the fallback if Docling can't be
  used, and extraction can run from the PDF alone.
- **Plain text extraction.** It loses table structure, which is exactly the content the
  assessment depends on.
- **Have the AI read the PDF in every step.** It multiplies the cost, and lets different
  steps read the same page differently.

## Consequences

- One conversion step (`uv run`) before assessment. Docling downloads its layout
  models the first time it runs.
- The Markdown and the extract file are checkpoints a person can review before any
  judgment is made. An extraction error is fixed once, not repeated in later steps.
- PDF checking is limited to criteria, code and diagram pages, typically 3–7 pages per
  measure. That keeps the extra cost small.

## Follow-up

On the pilot measures, compare Docling Markdown against the PDF for:

- missing or wrongly transcribed codes in tables
- codes placed under the wrong population label (already seen once, in 052)
- wrong page numbers
- token cost per measure, Markdown versus PDF

Because of the label error in 052, the PDF check in step 3 stays mandatory for the full
run unless later evidence shows the errors are limited to a pattern that can be detected
automatically. Record the outcome in a new ADR.
