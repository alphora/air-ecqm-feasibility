# PDF conversion comparison

Measures how well several PDF-to-text tools read the five pilot MIPS CQM specs, scored
against the verified extracts in `reports/work/`. The findings and the recommendation are in
[`results.md`](results.md). Nothing here is installed into the project: each tool is run
with `uv run --with` and the script's scoring half uses only the standard library.

Needs the pilot inputs (`inputs/specs/*.pdf`, `inputs/specs-md/*.md`, `reports/work/*.json`),
which are git-ignored. Output goes to `.cache/pdf-conversion/` (also git-ignored).

## Rerun

From the repo root:

```sh
uv run --with pypdf python research/pdf-conversion/compare.py extract pypdf pypdf-layout
uv run --with pdfplumber python research/pdf-conversion/compare.py extract pdfplumber pdfplumber-layout
uv run --with "pymupdf<2" python research/pdf-conversion/compare.py extract pymupdf pymupdf-sort
uv run --with pymupdf4llm python research/pdf-conversion/compare.py extract pymupdf4llm
uv run python research/pdf-conversion/compare.py extract mutool docling docling-notables
uv run python research/pdf-conversion/compare.py score
```

- `extract <tool>...` writes per-page text to
  `.cache/pdf-conversion/text/<tool>/<spec>.json`, with the runtime. `mutool` needs the
  `mutool` command on the PATH. `docling` reads the existing `inputs/specs-md/*.md`;
  `docling-notables` runs Docling again with table structure off (about 2 minutes).
- `score` reads every tool found in the cache. Add tool names to limit it, and
  `--json FILE` to save the full per-spec detail (failures, missing codes, parser output).

## What is scored

- **Code recall**: ground-truth codes found as whole tokens on their cited pages. Reported
  as "any cited page" and as every (code, page) pair on pages that have a text layer.
- **Spurious codes**: code-like tokens on criteria pages that are not ground-truth codes.
- **Label association**: for each code used under Performance Met / Performance Not Met /
  Denominator Exception / Denominator Exclusion, the nearest preceding population label on
  the page must match, and no occurrence on its cited pages may sit under a different label.
  Section headings end a label's scope. Population `codeIds` are added to `usedIn`.
- **Reading order**: six consecutive sentences on 503 page 9
  (`reading_order_503_p9.json`) must each appear whole and in order.
- **Template parser**: a prototype that splits a page into label blocks and flags any
  Performance Met, Performance Not Met or Denominator Exception block that does not hold
  exactly one code.

The unit tests are in `tests/test_research_compare.py`.
