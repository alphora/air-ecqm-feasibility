# Report Format

Each measure gets its own folder, `reports/<number>-<short-name>/` (for example
`reports/052-copd-spirometry/`), named from `measure.shortName` in lowercase kebab-case,
or from the first words of the title if there is no short name. It holds two files:

- `<number>.json` — the findings, in the structure defined by
  [`report.schema.json`](report.schema.json). This is the source of truth.
- `<number>.md` — a readable report generated from the JSON, with a link back to the
  summary.

Every report and the summary start with a **Reading This Report** section that explains
the finding IDs and links to the criteria and the severity and scoring rules. A finding
ID is `<measure>-<criterion>-<index>`, for example `052-C3-01`, the first C3 finding for
measure 052. Indexes count within one measure and one criterion. In the Findings
section, each criterion's findings are listed in ID order.

A new report written as `reports/<number>.json` is moved into its folder by
`scripts/score.py`, which also renames the folder if the short name changes.

Two roll-up files cover all measures:

- `reports/summary.csv` has one row per measure: the score, the class (band), the
  findings that set the class, the workload, the flags, the blocking findings, the
  sub-scores and the number of findings at each severity.
- `reports/summary.md` is the roll-up report, with each measure number linked to its
  report. It ranks the measures by score, lists
  measures **blocked by non-technical issues** in a separate section, and lists measures
  with no specification.

## Markdown Report Sections

1. **Header** — measure number, title, steward, the spec document and year used, whether
   the measure has substantive changes for the target program year, the target
   environment versions, the AI model and the run date.
2. **Score** — overall score and class, which findings set the class, the workload, any
   blocking non-technical issue, the flags (major C5 concerns), and the C1–C5 sub-scores
   (ADR-0013).
3. **Summary** — 3–5 plain-language sentences for a non-technical reader.
4. **Findings** — grouped by criterion, in ID order. Each finding is a sub-section headed
   by its ID, so it can be linked to (for example `052.md#052-c3-01`). It lists the
   severity and confidence as bullets, then the finding, the evidence (one bullet per
   item) and the recommendation. Sub-sections are used instead of a table because
   GitHub pads table cells heavily. The Score section and the summary link finding IDs to
   these headings.

5. **Data element mapping** — spec data element → US Quality Core profile and element →
   code system / value set → status. A direct mapping appears only here, with no finding
   ([ADR-0014](../docs/adr/0014-design-decisions-and-direct-mappings.md)).
6. **Items to verify** — every `unverified` finding, and every assumption about MADiE
   support.

## Evidence Rule

Every finding must cite evidence:

- the spec page or section it comes from, and
- where relevant, the specific code, value set (OID), US Quality Core profile, or
  existing eCQM.

A finding without evidence is not included in the report.

## Measures Without a Specification

If no spec document is available for a measure, the report records that and contains no
findings or score. The AI must not guess at the measure's logic.
