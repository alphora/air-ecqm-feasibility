# PDF-to-text comparison for specification reading

Evidence for revisiting [ADR-0009](../../docs/adr/0009-reading-specification-pdfs.md).
Rerun with the steps in [`README.md`](README.md). Measured on 2026-12-10 on a Mac (Apple
silicon, CPU only).

## Summary

- On the five pilot specs, plain text taken straight from the PDF's text layer is as
  accurate as it can be scored: every code is found and every code sits under the right
  population label. This holds for pypdf, pdfplumber, PyMuPDF, pymupdf4llm and mutool.
- Docling is the least accurate tool tested. It put codes under the wrong label on 7 pages,
  in all five specs. The pilot recorded only 2 of those pages.
- The label errors are all one kind: Docling detaches a label from its text when the PDF
  lists the labels and their text as two columns. A short check (every Performance Met,
  Performance Not Met and Denominator Exception block must hold exactly one code) flagged all
  7 pages and raised no false alarm on plain text.
- **Recommendation:** read specs with **pypdf** plus a small template parser that flags
  broken blocks. Check against the PDF only the flagged pages and the image-only pages. Drop
  Docling from the default install (about 1.7 GB, about 3 minutes per 75 pages). Details and
  limits are at the end.

## Method

- **Ground truth:** `reports/work/{052,277,279,398,503}-extract.json`: 394 codes, 75 pages.
  Each was transcribed from Docling Markdown, then checked code by code and label by label
  against the PDF (the PDF wins). Population `codeIds` were merged into `usedIn`, because the
  503 extract lists its Performance Met, Performance Not Met and Denominator Exception codes
  as plain `numerator` in `usedIn`.
- **Tools:** each run on all five PDFs, text split per page. Docling output is the existing
  `inputs/specs-md/*.md`. Each tool ran in its own throwaway virtualenv (outside the repo).
- **Code recall:** ground-truth code found as a whole token (so `J44.9` does not match inside
  `J44.89`) on a page the extract cites. "Any cited page" is the lenient version.
  "Text pairs" requires every (code, page) pair on a page that has a text layer.
- **Label association:** for 465 code uses labelled Performance Met, Performance Not Met,
  Denominator Exception or Denominator Exclusion, the nearest preceding population label on
  the page must match, and no occurrence on the cited pages may sit under a different label.
  Section headings (DENOMINATOR, NUMERATOR, COMPONENT n and so on) end a label's scope. Labels
  are found in plain text, Markdown tables and merged lines, ignoring emphasis marks.
- **Reading order:** six consecutive Rationale sentences on 503 page 9, taken from the PDF
  and checked against a rendered image of the page.
- **Spurious codes:** code-like tokens on criteria pages that are not ground-truth codes.
- **Hand checks:** the Docling failures on 052 p3, 277 p3, 279 p2, 398 p3 and p5, and 503 p6
  were each read against the mutool text. The layout of 052 p1 and p4, 398 p3, 503 p3 and
  p9 was checked by rendering the pages.

## Results

### Totals across the five specs

| Tool | Code recall (any page) | Code recall (text pairs) | Label accuracy | Spurious codes |
| --- | --- | --- | --- | --- |
| Docling (existing output) | 394/394 | 881/881 | 455/465 (97.8%) | 0 |
| Docling, table structure off | 394/394 | 881/881 | 458/465 (98.5%) | 0 |
| pypdf | 394/394 | 881/881 | 465/465 | 0 |
| pypdf, layout mode | 392/394 | 879/881 | 464/465 (99.8%) | 0 |
| pdfplumber | 394/394 | 881/881 | 465/465 | 0 |
| pdfplumber, layout mode | 394/394 | 881/881 | 465/465 | 0 |
| PyMuPDF `get_text()` | 394/394 | 881/881 | 465/465 | 0 |
| PyMuPDF, `sort=True` | 394/394 | 881/881 | 465/465 | 0 |
| pymupdf4llm | 394/394 | 881/881 | 465/465 | 0 |
| mutool `draw -F txt` | 394/394 | 881/881 | 465/465 | 0 |

Zero spurious codes everywhere. That count is only meaningful because the pages do contain
code-like tokens (59 on the 052 criteria pages, for 35 ground-truth codes that repeat across
pages), so a garbled code would have shown up.

### Label accuracy per spec (correct of scored uses)

| Tool | 052 | 277 | 279 | 398 | 503 |
| --- | --- | --- | --- | --- | --- |
| Docling | 6/9 | 2/3 | 1/3 | 62/64 | 384/386 |
| Docling, table structure off | 6/9 | 3/3 | 3/3 | 62/64 | 384/386 |
| pypdf | 9/9 | 3/3 | 3/3 | 64/64 | 386/386 |
| pypdf, layout mode | 8/9 | 3/3 | 3/3 | 64/64 | 386/386 |
| pdfplumber (both modes) | 9/9 | 3/3 | 3/3 | 64/64 | 386/386 |
| PyMuPDF (both), pymupdf4llm, mutool | 9/9 | 3/3 | 3/3 | 64/64 | 386/386 |

The 503 and 398 counts are inflated by repetition: the same exclusion codes are counted once
per submission criteria. The independent evidence is smaller than 465, which is why the
failures below are listed individually.

### Failure cases by tool

**Docling** (all confirmed by reading the Markdown against the PDF text):

| Page | What Docling did | Effect |
| --- | --- | --- |
| 052 p3 | Three "Denominator Exception:" labels listed with no text | M1215, M1213, M1217 under Performance Not Met |
| 277 p3 | Table row split: the end of the exception text moved into the next row | G8843 under Performance Not Met |
| 279 p2 | Same row split across the three numerator rows | G8851 and G8854 each under the label of a neighbour |
| 398 p3, p5 | Performance Met and Performance Not Met labels merged into one cell, codes in another | G9432 scored under Performance Not Met |
| 503 p6, p8 | "Performance Met:" and "Performance Not Met:" listed together, then both texts | M1347 and M1348 under Performance Not Met |
| 503 p9 | Rationale sentences interleaved | 4 of 6 test sentences intact |

Only 052 p3, 398 p5 and 503 p9 are in the extracts' `discrepancies`. The other five pages
were fixed in the extract without being logged, so the pilot understated the problem.
Code recall is not affected: Docling copied every code.

**Docling with table structure off** (`do_table_structure=False`): does not fix it. 052 p3,
398 p3 and 503 p6/p8 are still wrong. It fixes 277 and 279 only. It is about 25 percent
faster (136 s for 75 pages), and still gives 4 of 6 sentences intact on 503 p9.

**pypdf layout mode** inserts spaces inside words and codes (for example `(M     1214)` and
`s pirometry`), so M1214 and M1218 on 052 are not found, and only 4 of 6 sentences on 503 p9
are intact. Do not use layout mode on this template.

**pymupdf4llm** is correct once the Markdown emphasis (`**_Denominator Exception:_**`) is
stripped, but it merges lines into long paragraphs and puts label and text inline. It is
the slowest of the non-Docling tools and the heaviest install.

**pypdf, pdfplumber, PyMuPDF, mutool** (plain mode): no failures found.

### Reading order (503 p9)

All tools except Docling (both runs) and pypdf layout mode kept 6 of 6 sentences intact and
in order. Docling kept 4 of 6; the other two are interleaved with the neighbouring paragraph.

### Tables

The criteria pages have no ruled or boxed data tables. The Performance Met, Denominator
Exception and Performance Not Met options are a borderless two-column layout (label on the
left, text on the right), checked by rendering 052 p4 and 398 p3. Code lists are comma
separated lines (503 p3). Plain-text tools output each label followed by its text, in order,
and nothing was scrambled. pdfplumber found a ruled table only on the 052 cover page and
on 279 p3; the cover page text is correct in plain text.

The two-column layout is exactly what makes Docling go wrong: it reads it as a table and
may separate the label column from the text column.

### Size and runtime

Characters after collapsing whitespace, all five specs (75 pages). A token is about 4
characters.

| Tool | Characters | About tokens | Seconds, 75 pages |
| --- | --- | --- | --- |
| Docling | 170,786 | 43,000 | about 180 (reported; not re-run) |
| Docling, table structure off | 172,427 | 43,000 | 136 |
| pypdf | 169,241 | 42,000 | 1.1 |
| pdfplumber | 169,166 | 42,000 | 3.2 |
| PyMuPDF | 169,316 | 42,000 | 0.3 |
| pymupdf4llm | 177,290 | 44,000 | 9.8 |
| mutool (includes process start) | 169,316 | 42,000 | 0.3 |

Text size does not distinguish the tools: about 560 tokens per page for all. Plain-text
output has no markup overhead. Layout modes pad with spaces (pdfplumber layout is 2.5 times
larger before whitespace is collapsed).

Claude Code reading the PDF directly (not run, estimate only): each page is sent as text plus
an image, roughly 3,000 to 4,000 tokens, about 225,000 to 300,000 tokens for these 75 pages.
That is 5 to 7 times the text cost, paid again by every step that reads the PDF. Expect about
2,500 pages for the 165-spec corpus: about 1.4 million tokens as text, against about 8 to
10 million as PDF pages.

### License, install and runtime

| Tool | Version | License | Install size | Notes |
| --- | --- | --- | --- | --- |
| Docling | 2.158.0 | MIT | 1.2 GB venv (torch 594 MB) plus about 0.5 GB models in `~/.cache/huggingface` | No GPL or AGPL in 110 installed packages (metadata check). Downloads models on first run |
| pypdf | 7.3.1 | BSD-3-Clause | 2 MB | Pure Python |
| pdfplumber | 0.11.11 | MIT | 43 MB | Includes pdfminer.six (MIT) and pypdfium2 (BSD/Apache) |
| PyMuPDF | 1.28.2 | **AGPL-3.0** or Artifex commercial | 54 MB | Flag for distribution |
| pymupdf4llm | 2.2 | PyMuPDF is **AGPL-3.0**; the 4llm and layout wheels declare no license | 220 MB | Pulls PyMuPDF 2.2, pymupdf-layout, onnxruntime, numpy |
| mutool (MuPDF) | 1.28.5 | **AGPL-3.0** | Homebrew binary | Not on Windows by default |
| pdftotext (poppler) | not installed | GPL | not measured | Not tested; the Read tool also needs `pdftoppm` |

The Read tool fails on PDFs here: "pdftoppm is not installed" (confirmed in this session).
Page images can be made without poppler: pypdfium2, installed with pdfplumber, rendered a page
in 1.8 seconds.

## Template parser prototype

The spec template prints each population as a label followed by its text and code. The
prototype (`parse_blocks` and `review_flags` in `compare.py`, about 60 lines) starts a block
at each label and ends it at the next label or section heading. Every code in the block
belongs to that label. It also flags any Performance Met, Performance Not Met or Denominator
Exception block with zero or several codes.

| Input text | Code-label pairs correct | Precision | Recall | Flagged blocks |
| --- | --- | --- | --- | --- |
| pypdf, pdfplumber (both), PyMuPDF (both), mutool | 181/181 | 100% | 100% | 0 |
| pymupdf4llm | 181/181 | 100% | 100% | 0 |
| pypdf layout | 180/181 | 100% | 99.4% | 1 |
| Docling | 172/181 | 95.0% | 95.0% | 16, on 7 pages |
| Docling, table structure off | 176/181 | 96.7% | 97.2% | 10, on 4 pages |

Every page where Docling's labels are wrong was flagged, and no page was flagged that was
not wrong. On plain text from the PDF there were no flags, so the check has no false alarms
on these five specs. This answers the ADR-0009 follow-up: the Docling errors do follow a
pattern that can be detected automatically.

Caveats: the rules were tuned on these five specs (one prose false positive, a sample
calculation line ending in "Performance Not Met", was fixed along the way). The "one code per
block" invariant held on all five, but it is not proven for the other 160. Population
text beyond codes is not parsed.

## Recommendation

1. **Use pypdf plain `extract_text()` as the default reader.** It scored as well as any tool
   (all 394 codes, all 465 label uses, in order), is BSD licensed, is a 2 MB pure-Python
   install that works the same on macOS and Windows, and takes about a second for all five
   specs. pdfplumber (MIT, 43 MB) is the second choice, and a useful cross-check because it
   uses a different engine and a few differences between the two would be a cheap warning.
2. **Add the template parser to the extraction step** and treat its flags as the trigger for
   a PDF check. Check against the PDF only flagged blocks, pages with no text layer (the flow
   diagrams: 4 to 6 per spec here) and anything the parser cannot place. This replaces the
   mandatory PDF check of every criteria and code page with a targeted one, and it cuts the
   largest cost in ADR-0009 (reading 3 to 7 pages per measure as images).
3. **Drop Docling from the default install.** It added the errors, not the accuracy, on
   this template; its install is about 800 times larger than pypdf; it takes minutes per
   spec. Keep it as an optional fallback (`uv run --with docling`) for PDFs outside the CMS
   template, or scanned PDFs that need OCR, where plain text finds nothing.
4. **Avoid AGPL tools** (PyMuPDF, pymupdf4llm, mutool) in anything handed to
   sub-contractors. They add no accuracy here.
5. **Do not use layout modes.** They add spaces inside codes (pypdf) or add size with no gain
   (pdfplumber).
6. Record the outcome in a new ADR that supersedes ADR-0009 once the points below are
   settled.

## What was not measured

- Only 5 of about 165 specs. Other specs may use different table styles, or have no text
  layer. Run the parser over the full corpus and review every flag before trusting the
  "one code per block" check.
- The ground truth was derived from Docling Markdown and corrected against the PDF. It might
  share a mistake with the PDF text layer (a wrong glyph or a label drawn as an image). Plain
  text cannot catch that; image-only pages still need to be viewed.
- Flow-diagram pages (image-only in every spec) were not read by any tool. Nothing here
  measures OCR.
- Docling runtime was not re-run for the default pipeline (reported figure: about 3 minutes
  for 75 pages). The table-structure-off run took 136 seconds, once.
- Claude Code native PDF reading was not run (the Read tool cannot render PDFs here); its
  token cost is an estimate, and its accuracy is not measured.
- pdftotext (poppler) is not installed, so it was not measured. Its output is expected to be
  close to mutool's. Windows was not tested. pypdf and pdfplumber ship wheels for it.
- The license of pymupdf4llm and pymupdf-layout is not declared in their wheel metadata;
  confirm before any use.
