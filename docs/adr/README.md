# Architecture Decision Records

This folder records the significant decisions behind this tool: what was decided, why,
and what follows from it. Each record is short and is not rewritten once accepted. If a
decision changes, a new record supersedes the old one.

## Format

Each ADR has a **Status**, **Context**, **Decision** and **Consequences** section. New
ADRs copy [`template.md`](template.md) and take the next number.

Status values: `Proposed`, `Accepted`, `Superseded by ADR-NNNN`, `Deprecated`.

## Index

| ADR | Title | Status |
| --- | --- | --- |
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-python-with-uv.md) | Use Python, managed with uv | Accepted |
| [0003](0003-report-validation-with-jsonschema.md) | Validate reports with `jsonschema` | Accepted |
| [0004](0004-scores-calculated-from-findings.md) | Calculate scores from findings, not by the AI | Accepted |
| [0005](0005-source-documents-not-in-repo.md) | Keep source documents out of the repository | Accepted |
| [0006](0006-vsac-access.md) | Check terminology against VSAC, with a fallback when no key is set | Accepted |
| [0007](0007-additional-checks-beyond-criteria.md) | Add checks beyond the AIR criteria | Accepted |
| [0008](0008-scoring-design.md) | How the scoring scale was designed | Accepted (values to be calibrated; overall formula replaced by ADR-0013; quality-data-code grading amended by ADR-0014) |
| [0009](0009-reading-specification-pdfs.md) | Reading specification PDFs | Superseded by ADR-0010 |
| [0010](0010-read-specs-with-pypdf-and-template-parser.md) | Read specs with pypdf and a template parser | Accepted (parser to be validated on all specs) |
| [0011](0011-depend-on-cqf-skills.md) | Depend on the cqf-skills plugins, pinned to a commit | Accepted |
| [0012](0012-overall-score-is-mean-of-criteria.md) | The overall score is the mean of the criterion sub-scores | Superseded by ADR-0013 |
| [0013](0013-effort-class-and-workload-score.md) | Score by effort class and workload | Accepted (workload scale to be calibrated) |
| [0014](0014-design-decisions-and-direct-mappings.md) | Grade terminology by design decisions; direct mappings are not findings | Accepted |
| [0015](0015-only-faithful-cql-means-faithful.md) | "The only faithful CQL" is judged against the model, not against capture today | Accepted |
| [0016](0016-code-ids-wider-than-three-digits.md) | Extract code ids allow more than three digits | Accepted |
