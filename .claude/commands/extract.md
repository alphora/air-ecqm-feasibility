---
description: Transcribe measure spec(s) into reports/work/<n>-extract.json (facts only, with page numbers)
argument-hint: <measure number(s), e.g. 052 277 | all>
---

# Extract Measure Specifications

Create a specification extract for each measure in: `$ARGUMENTS`
(`all` means every `inputs/specs/*_Measure_<n>_*.pdf`).

See `docs/adr/0009-reading-specification-pdfs.md` for why it works this way.

## Before Starting

1. For each measure `<n>`, find the PDF `inputs/specs/*_Measure_<n>_*.pdf`. If it's
   missing, tell the user and skip that measure.
2. If `inputs/specs-md/<same name>.md` is missing, run
   `uv run python scripts/convert_specs.py inputs/specs/<pdf>` first.
3. If `reports/work/<n>-extract.json` already exists, ask before overwriting it.

## Delegate One Sub-Agent per Measure

Run measures in parallel, one sub-agent each (model **haiku**, effort **medium**).
Give each sub-agent the brief below, with `<n>`, `<pdf>` and `<md>` filled in. When they
finish, run the checks under **After the Sub-Agents Finish**.

### Sub-Agent Brief

Transcribe MIPS CQM measure **`<n>`** into a structured JSON extract. You are a careful
transcriber: record only what the spec says, never judge feasibility, never invent or
"fix" codes.

- **Markdown (primary source):** `inputs/specs-md/<md>`. Pages are marked
  `<!-- page: N -->`; use N as the page number. Text is HTML-escaped (`&lt;` is `<`,
  `&gt;` is `>`, `&amp;` is `&`); unescape it in the output.
- **PDF (for verification):** `inputs/specs/<pdf>`. Read only the pages named below. If
  the Read tool can't render a PDF page, use PyMuPDF from the project environment: get
  text with `uv run python -c "import fitz; print(fitz.open('<path>')[<page-1>].get_text())"`,
  or render the page to a PNG in a temp folder and view it.
- **Output schema:** `rubric/extract.schema.json`. Read it first and follow it exactly;
  extra properties are rejected.
- **Output:** `reports/work/<n>-extract.json`. Write nothing else. Don't run git commands.

Steps:

1. Read the schema, then the whole Markdown file.
2. Fill in `measure`: number, title, description, steward, measureType, highPriority,
   reportingFrequency, inverseMeasure if stated, and pages.
3. Fill in `source`: specFile, specYear (from the file name), markdownFile, readFrom
   `markdown+pdf`, and pdfPagesChecked (the pages you actually read in the PDF).
4. Fill in `submissionCriteria`: one entry per submission criteria (use id `"1"` if the
   spec defines only one). For each, list its populations with the spec's own label,
   the criteria text, pages and codeIds.
5. Fill in `codes`: every code in the spec, one entry per code, with ids K001, K002…
   in order of first appearance.
   - A range is one entry with `isRange: true`.
   - Set `qualityDataCode: true` for HCPCS M-codes, quality-reporting G-codes
     (G8000–G9999) and CPT Category II codes, including those used in the denominator.
     Billing G-codes such as G0438 (annual wellness visit) are **not** quality-data
     codes. Record CPT II modifiers in `modifier`, and put what the code reports in
     `meaning`.
   - Record `usedIn` as e.g. `1:denominator`.
   - If the spec doesn't name a code system, use `Not named in spec`.
6. Fill in `dataElements` with the clinical concepts the measure depends on (category,
   timing wording, codeIds, pages), then `instruments`, `definitions`, `riskAdjustment`
   and `stratification` if present.
7. **Verify against the PDF (required).** For every page with population criteria or
   codes, read the PDF page and compare:
   - every code, one by one
   - **which population label each code sits under**. Docling sometimes drops labels in
     label/value layouts. In measure 052 it put Denominator Exception codes under
     Performance Not Met.

   Set `pdfVerified: true` on each confirmed code. Record any mismatch in
   `discrepancies`; the PDF wins. Render and view any page whose Markdown is mostly
   `<!-- image -->` placeholders, such as flow diagrams. If it shows codes or criteria
   that aren't in the text, add them and add a note.
8. Validate, and fix until there are 0 errors:
   `uv run python scripts/check_extract.py reports/work/<n>-extract.json`

Report back briefly with counts (submission criteria, populations, codes,
quality-data codes, pdfVerified codes, data elements, discrepancies), the PDF pages you
read, and anything ambiguous.

## After the Sub-Agents Finish

For each extract:

1. Run `uv run python scripts/check_extract.py reports/work/<n>-extract.json`. It checks
   the schema, references between fields, quality-data flags, and that every code-like
   token in the Markdown is in the extract.
2. Summarize the results for the user, highlighting discrepancies and anything the
   sub-agent was unsure about.
