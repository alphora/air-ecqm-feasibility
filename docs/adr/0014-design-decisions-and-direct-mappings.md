# ADR-0014: Grade Terminology by Design Decisions; Direct Mappings Are Not Findings

- **Status:** Accepted. Amends the Grading Rules added to [ADR-0008](0008-scoring-design.md)
  (Update, 2026-12-11). Severity levels, points and the score formula
  ([ADR-0013](0013-effort-class-and-workload-score.md)) are unchanged.
- **Date:** 2026-12-14

## Context

On 2026-12-14 measure 052 was assessed twice, from the same extract, terminology file, model
and skills. Both runs landed in the Moderate class, and both reviewers confirmed the
class-setting grades. But the runs scored 70 (workload 74) and 68 (workload 87), and their
reviewers settled two questions in opposite ways, because the rubric answers each of them
two ways.

1. **Is a new value set for a quality-data code minor or moderate?** The severity table's
   minor example is "Author a new value set from codes in a VSAC code system". The table
   for replacing quality-data codes grades "New value sets or a design decision about
   which data counts" as moderate. The first reviewer kept 052-C1-01 (the spirometry
   codes) minor under the first rule and moved the pre- or post-bronchodilator decision to
   C3. The second kept it moderate under the second rule and took the same decision out of
   C3. Neither table says whether a retired VSAC value set counts as cover, and in the
   second run every value set cited for the quality-data codes was retired.
2. **Is a direct profile mapping a finding?** C2 asks for every data element to be mapped,
   and for elements with no suitable profile, an extension or a negation profile to be
   flagged ([criteria](../../rubric/criteria.md)). It doesn't say whether a mapping with
   no gap is a finding. The pilot reports record such mappings as trivial findings
   (277-C2-02, 279-C2-01, 279-C2-02) or minor ones (277-C2-01, 503-C2-04), grouped
   differently in each. The first 052 run recorded one minor mapping finding and the
   second recorded two. The second reviewer said a direct mapping is not a finding at all.

These two questions account for 8 of the 13 points of workload between the 052 runs.

ADR-0008's Update already grades a replacement by what it needs, so that measures can reach
the High class. This ADR finishes that rule by saying which need makes the work moderate.

## Decision

### 1. A Design Decision, Not a New Value Set, Makes Terminology Work Moderate

A quality-data-code replacement is graded by what it needs:

| Replacement needs | Severity |
| --- | --- |
| Active published value sets already cover the clinical data | Minor |
| A new value set whose codes the spec determines | Minor |
| A design decision about which data counts, with or without a new value set | Moderate |
| No structured equivalent, after the checks for major | Major |

- **Cover** means an **active** value set in VSAC (the eCQM release, another published value
  set, or a published eCQM's value set) whose codes match the clinical data. A retired
  value set covers nothing. It can seed a new value set, which is then graded by the table.
  Taking out codes that plainly don't match the spec's concept is authoring, not a design
  decision: for example, dropping "FEV1/FVC percent change" from the active FEV1/FVC value
  set 2.16.840.1.113762.1.4.1219.124.
- **A design decision** is needed when the spec doesn't determine which codes or data count,
  so the conversion must choose between readings that count different patients, and the
  steward should sign off. Signs: the spec gives only examples ("e.g.", "such as"), leaves
  a parameter open (pre- or post-bronchodilator results, which drug classes count), or
  names a concept that published value sets define differently. It is **not** a design
  decision when the spec lists the codes (even if it allows others that "meet the intent"),
  or names a concept that maps one-to-one to codes, such as a telehealth encounter to the
  virtual encounter class.
- **Each decision is recorded once, under its owner.** Which codes count belongs to the C1
  finding that replaces the quality-data code. Which profile or source holds the data
  belongs to C2. Timing, thresholds and how values are compared belong to C3. The pre- or
  post-bronchodilator choice in 052 is a choice between LOINC codes, so it is C1.

The severity table is unchanged. Outside quality-data codes, authoring a value set from
codes the spec lists stays minor, the table's own example.

### 2. A Direct Mapping Goes in the Data Element Table, Not in the Findings

- Every data element is still mapped to a US Quality Core 0.5.0 profile and element in
  `dataElements`. A **direct** mapping has no finding: its entry has status `mapped`, the
  profile and element, and no `findingIds`.
- **Direct** includes the general-purpose profiles where the QDM-to-US Quality Core mapping
  puts the QDM datatype: for example Diagnostic Study, Performed to Observation Clinical
  Result (the mapping names pulmonary-function testing), and Symptom to Simple Observation.
- A C2 finding is recorded only when an element needs more than a direct mapping: no
  suitable profile, an extension, a negation profile, a choice between profiles that
  changes which data counts, or an instrument or assessment result that needs LOINC-coded
  observations. These are graded by the severity table, as now.
- A criterion with no findings has a sub-score of 100. Each report's data element table
  still shows that every element was mapped.

## Worked Examples

The decision applied by hand to the current reports, then scored with `rubric/scoring.json`
and the scoring code in `scripts/feasibility/scoring.py`:

| Report | Change | Workload | Overall |
| --- | --- | --- | --- |
| 052, first run (2026-12-14) | 052-C1-01 minor → moderate (pre/post decision); 052-C2-01 dropped | 74 → 76 | 70 → 69 |
| 052, second run (2026-12-14) | 052-C2-02 and 052-C2-03 dropped | 87 → 81 | 68 → 69 |
| 277 | 277-C2-01 and 277-C2-02 dropped | 63 → 59 | 51 → 52 |
| 279 | 279-C2-01 and 279-C2-02 dropped | 79 → 77 | 69 (no change) |
| 398 | No direct-mapping findings | 84 (no change) | 48 (no change) |
| 503 | 503-C2-04 dropped | 78 → 75 | 69 → 70 |

The two 052 runs now score the same. The 5 points of workload still between them come from
how the other issues are split into findings (for example symptom timing as its own C3
finding), which this ADR doesn't address. No measure changes class. The pilot rows show the
mapping change only: their quality-data-code findings still need re-checking against the
new table (see Consequences).

## Alternatives Considered

- **Let the quality-data-code table win: every new value set for a replacement is
  moderate.** The same authoring work would be graded differently depending on whether a
  quality-data code is involved, against the severity table's definition of moderate (a
  design decision). eCQM-release coverage is low (1 of 10 data elements in 052), so nearly
  every replacement would be moderate, the problem ADR-0008's Update fixed.
- **Make every new value set moderate, everywhere.** The same objection, more strongly:
  almost every measure would be at least Moderate.
- **Count retired value sets as cover.** Retired sets aren't maintained and can be out of
  date: the retired long-acting bronchodilator set 2.16.840.1.113762.1.4.1182.60 includes
  inhaled-steroid-only products. They are evidence for authoring, not cover.
- **Record each direct mapping as a trivial finding.** Workload would grow with the number
  of data elements rather than with difficulty, and would still depend on how assessors
  group mappings, which is where the variance comes from.
- **One trivial finding per measure for all direct mappings.** Predictable, and it costs 1
  point. But the data element table already shows the mappings, and a finding that records
  no issue reads as a problem to non-technical readers.
- **Keep current practice.** Trivial or minor at the assessor's choice, grouped any way: the
  variance described in Context.

## Consequences

- **Rubric text changed with this ADR:**
  - `rubric/severity-and-scoring.md`: the Replacing Quality-Data Codes table, the
    definitions of cover and design decision, the owner of each decision, and a new rule
    for direct mappings.
  - `rubric/criteria.md`: the C1 grading sentence and the C2 checks.
  - `.claude/commands/assess.md`: the C1 and C2 parts of the brief, and two reviewer
    checks: no direct mapping is recorded as a finding, and each design decision is
    charged once.
  - `rubric/report-format.md`: direct mappings appear only in the data element table.
  - `docs/starter-prompt.md`: the rule for quality-data codes in the supervised-run prompt.
- **No schema or code change.** `dataElements[].findingIds` is already optional, and
  `check_consistency` requires no finding per criterion or per data element. Tests cover a
  report with a direct mapping and no C2 findings, and this ADR's worked examples.
- **Existing reports are re-checked before their scores are compared**, as ADR-0008's
  Update requires: drop direct-mapping findings and their `findingIds`, and re-grade each
  quality-data-code finding by the new table.
- **"Design decision" still needs judgement.** The signs listed narrow it, and the reviewer
  still confirms each class-setting grade.
- **Mappings carry no evidence.** `dataElements` has no evidence field, so the source of a
  direct mapping (for example the QDM mapping page) isn't cited. If reviewers need it, an
  optional field is a schema change with its own tests.
- **Not decided here:** 277-C1-03 grades a replacement trivial because it needs no new
  terminology (logic over data the measure already uses replaces it), though the table's
  lowest grade is minor. Whether such replacements are trivial is left open.
