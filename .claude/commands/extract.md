---
description: Transcribe measure spec(s) into reports/work/<n>-extract.json (facts only, with page numbers)
argument-hint: <measure number(s), e.g. 052 277 | all>
---

# Extract Measure Specifications

Create a specification extract for each measure in: `$ARGUMENTS`
(`all` means every `inputs/specs/*_Measure_<n>_*.pdf`).

See `docs/adr/0010-read-specs-with-pypdf-and-template-parser.md` for why it works this way.

## Before Starting

1. For each measure `<n>`, find the PDF `inputs/specs/*_Measure_<n>_*.pdf`. If it's
   missing, tell the user and skip that measure.
2. If `inputs/specs-md/<same name>.md` is missing, convert it (pypdf, takes a second):
   `uv run python scripts/convert_specs.py inputs/specs/<pdf>`. The file is plain text with
   `<!-- page: N -->` markers, and its header lists any image-only pages.
3. Run the template parser and keep its output for the sub-agent:
   `uv run python scripts/parse_spec.py <n> --json`. It lists each population label block
   (label, page, codes), the **flags** (blocks that break the template, which need a PDF
   check) and the image-only pages. If a spec has many flags, say so to the user before
   going on: it may not follow the template.
4. If `reports/work/<n>-extract.json` already exists, ask before overwriting it.

## Delegate One Sub-Agent per Measure

Run measures in parallel, one sub-agent each (model **haiku**, effort **medium**).
Give each sub-agent the brief below, with `<n>`, `<pdf>` and `<md>` filled in, and the
parser JSON for its measure (or tell it to run `parse_spec.py <n> --json`). When they
finish, run the checks under **After the Sub-Agents Finish**.

### Sub-Agent Brief

Transcribe MIPS CQM measure **`<n>`** into a structured JSON extract. You are a careful
transcriber: record only what the spec says, never judge feasibility, never invent or
"fix" codes.

- **Spec text (primary source):** `inputs/specs-md/<md>`. Plain text read from the PDF's
  text layer. Pages are marked `<!-- page: N -->`; use N as the page number.
- **Template parser:** `uv run python scripts/parse_spec.py <n> --json`. It gives, for each
  population label block (Performance Met, Performance Not Met, Denominator Exception,
  Denominator Exclusion and so on), the page and the codes in the block, plus `flags` and
  `imageOnlyPages`. **Use the blocks as the label and code skeleton**: the label a code sits
  under is the parser's, unless the PDF shows otherwise. Do not move a code to another label
  from your own reading of the text.
- **PDF (for verification):** `inputs/specs/<pdf>`. Read only the pages named below. The
  Read tool cannot render PDF pages here, so render a page to an image and view it:
  `uv run python scripts/render_page.py inputs/specs/<pdf> <page>` prints the PNG path
  (under `.cache/pages/`); then open that path with the Read tool.
- **Output schema:** `rubric/extract.schema.json`. Read it first and follow it exactly;
  extra properties are rejected.
- **Output:** `reports/work/<n>-extract.json`. Write nothing else. Don't run git commands.

Steps:

1. Read the schema, then the whole spec text file and the parser output.
2. Fill in `measure`: number, title, description, steward, measureType, highPriority,
   reportingFrequency, inverseMeasure if stated, and pages.
3. Fill in `source`: specFile, specYear (from the file name), markdownFile (the spec text
   file name), readFrom `markdown+pdf`, and pdfPagesChecked (the PDF pages you viewed).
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
7. **Verify against the PDF, but only where needed.** View these pages (render, then
   Read the PNG) and compare every code and **which population label each code sits
   under**:
   - every page holding a **flagged block** in the parser output;
   - every **image-only page** (flow diagrams and the like). If it shows codes or criteria
     that aren't in the text, add them and add a note;
   - **one sampled criteria page** per spec: a page with population labels that the parser
     did not flag (for example the first page with Performance Met blocks).

   Set `pdfVerified: true` only on codes you confirmed in the PDF. Leave it off for codes
   on unflagged pages that you did not view; the parser and text vouch for those. Record any
   mismatch between the text and the PDF in `discrepancies`; the PDF wins. If the sampled
   page disagrees with the parser, say so in your report: the template may not fit this
   spec, and every criteria page of it needs checking.
8. Validate, and fix until there are 0 errors:
   `uv run python scripts/check_extract.py reports/work/<n>-extract.json`

Report back briefly with counts (submission criteria, populations, codes,
quality-data codes, pdfVerified codes, data elements, discrepancies), the parser flags and
image-only pages and how you resolved each, the PDF pages you viewed, and anything
ambiguous.

## After the Sub-Agents Finish

For each extract:

1. Run `uv run python scripts/check_extract.py reports/work/<n>-extract.json`. It checks
   the schema, references between fields, quality-data flags, that every code-like
   token in the spec text is in the extract, and that each code's population labels agree
   with the template parser (an error if the parser block is not flagged, a warning if it
   is: then the PDF decides).
2. Summarize the results for the user, highlighting discrepancies and anything the
   sub-agent was unsure about.
