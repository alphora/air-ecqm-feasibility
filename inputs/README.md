# Inputs

This folder holds the source documents for an assessment run. They are committed copies
of the official files ([ADR-0005](../docs/adr/0005-source-documents-not-in-repo.md),
Update).

## Layout

```text
inputs/
├── specs/          # 2026 MIPS CQM specification PDFs, e.g. 2026_Measure_052_MIPSCQM.pdf,
│                   # plus 2026_MIPS_CQM_Single_Source.xlsx
├── measure-list/   # MIPS 2027 measure list: the original .xlsx and the .csv export
├── priority-mvp/   # Priority MVP measures: .xlsx and .csv
└── specs-md/       # generated, git-ignored: text conversions of specs/
```

- `scripts/measure_info.py` reads **every** `.csv` in `measure-list/`, so keep only the
  measure-list CSV there.
- `specs-md/` is written by `scripts/convert_specs.py` with pypdf: plain text (despite the
  `.md` name) with `<!-- page: N -->` markers and a header that lists image-only pages.
  With `--engine docling` (an optional extra) it holds Markdown instead. See
  `docs/adr/0010-read-specs-with-pypdf-and-template-parser.md`.
- Don't edit the source files. Replace them only with a newer official release, in one
  commit.
