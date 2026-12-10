# Inputs

This folder holds the source documents for an assessment run. They are **not** stored
in the repository. Get them from the official source and copy them here.

## Expected Layout

```text
inputs/
├── specs/          # MIPS CQM specification PDFs, e.g. 2026_Measure_052_MIPSCQM.pdf
├── measure-list/   # MIPS CQM measure list spreadsheet (.xlsx or exported .csv)
└── specs-md/       # optional: Docling Markdown conversions of specs/ (same file names)
```

`specs-md/` is optional. See `docs/adr/0009-reading-specification-pdfs.md`.

Everything in this folder except this README is ignored by git.
