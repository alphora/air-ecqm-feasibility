# Inputs

This folder holds the source documents for an assessment run. They are **not** stored
in the repository. Get them from the official source and copy them here.

## Expected Layout

```text
inputs/
├── specs/          # MIPS CQM specification PDFs, e.g. 2026_Measure_052_MIPSCQM.pdf
├── measure-list/   # MIPS CQM measure list spreadsheet (.xlsx or exported .csv)
└── specs-md/       # optional: text conversions of specs/ (same file names, .md extension)
```

`specs-md/` is optional. `scripts/convert_specs.py` writes it with pypdf by default: plain
text (despite the `.md` name) with `<!-- page: N -->` markers and a header that lists
image-only pages. With `--engine docling` (an optional extra) it holds Markdown instead.
See `docs/adr/0010-read-specs-with-pypdf-and-template-parser.md`.

Everything in this folder except this README is ignored by git.
