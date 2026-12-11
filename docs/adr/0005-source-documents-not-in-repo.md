# ADR-0005: Keep Source Documents Out of the Repository

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

Assessments read source documents: the MIPS CQM specification PDFs and the measure list
spreadsheet. Committing copies would risk out-of-date or unofficial versions being
treated as the source of truth. The full specification set is also large.

## Decision

Source documents are **not committed**. Each user gets them from the official source
and puts them in the `inputs/` folder:

```text
inputs/
├── specs/          # MIPS CQM specification PDFs
└── measure-list/   # measure list spreadsheet (.xlsx or exported .csv)
```

`.gitignore` excludes `*.pdf`, `*.xlsx`, `*.xls`, `*.zip` and everything in `inputs/`
except its README.

Each report records which specification file and year it was based on.

## Alternatives Considered

- **Commit the documents.** Easier to start, but copies of uncertain origin would end up
  in the repository and could go stale.
- **Download them automatically.** Source locations and file names change from year to
  year, so a downloader would break often.

## Consequences

- Users must copy the documents in before the first run. The README explains how.
- Reports can be traced to the exact document used, which matters because the program
  year being assessed may be newer than the latest published specifications.
- Files the tool generates, such as reports and reference indexes, are committed as
  normal. The exceptions are **spec extracts and per-measure working files**
  (`reports/work/`: extracts, terminology evidence, measure-list rows) and **converted
  spec text** (`inputs/specs-md/`, plain text since ADR-0010). The extracts and spec text
  copy the criteria text and code lists word for word, so they are treated as source
  content and not committed. Anyone can rebuild them from the PDFs with `/extract`. Final
  reports still cite specific codes and pages as evidence.
