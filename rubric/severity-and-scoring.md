# Severity and Scoring

Each finding gets a severity. The feasibility score is **calculated** from the findings
by a script; it is never chosen directly by the AI. Anyone can recompute a score from
the findings in a report.

The values below are in [`scoring.json`](scoring.json), which the scoring script reads.

## Severity Levels

| Severity | Meaning | Example | Points |
| --- | --- | --- | --- |
| Trivial | Mechanical work; no design decision needed | Code already in a published eCQM value set | 1 |
| Minor | Small, well-understood work | Author a new value set from codes in a VSAC code system | 3 |
| Moderate | Needs a design decision or reinterpretation, but a known pattern exists | Negation rationale handled with an existing negation profile | 8 |
| Major | No faithful structured representation and no known pattern, after the checks below; conversion needs new EHR data capture or changes what the measure counts | A G-code that stands for a clinical judgment with no structured equivalent | 15 |
| Severe | Blocks faithful conversion with the current model, terminology or tooling | Required data element cannot be represented in US Quality Core 0.5.0 | 30 |

## Grading Rules

These rules sharpen the table above. They come from the 2026-12-11 test run, where most
disagreements between assessor and reviewer were about major versus moderate
([ADR-0008](../docs/adr/0008-scoring-design.md), Update).

### When a Finding Is Major

A C1–C4 finding is **major** in one of two cases, and in no other:

- **No home:** all three checks below find nothing, and the data would need new EHR
  data capture (it isn't recorded as structured data anywhere today).
- **Changed meaning:** even though the data has a home, the only faithful CQL counts a
  materially different set of patients or events than the spec. For example, a coded
  diagnosis standing in for clinical surveillance criteria that find most cases another
  way. Say what the spec counts, what the CQL would count, and why the difference is
  material.

Otherwise the finding is **moderate** at most, even when a design decision or steward
sign-off is still needed. Record each check as evidence (where you looked and what came
back):

1. **US Quality Core 0.5.0:** no profile and element can hold the data, including
   general-purpose ones (Simple Observation, Observation Clinical Result with `partOf` a
   Procedure, Procedure `performed[x]`, Condition onset).
2. **CMS QMD patterns:** no `cql:cms-qmd` pattern page covers it, including
   `pattern_observations`, `pattern_conditions`, `pattern_procedures` and
   `pattern_encounters`.
3. **Published precedent:** if the measure has a CMS eCQM ID, its published logic (for
   example the CQL on GitHub) has no equivalent. If you couldn't open it, the finding is
   at most `inferred`, and an unopened precedent is not evidence of "no pattern".

Two things are never major on their own:

- Data that exists but is often held outside the EHR. That is a C5 flag.
- "No code exists". Request or define a code: moderate.

### Replacing Quality-Data Codes

Replacing a quality-data code (M-codes, quality G-codes, CPT II) with clinical data is
expected in every conversion. Grade it by what the replacement needs:

| Replacement needs | Severity |
| --- | --- |
| Published value sets (VSAC, eCQM release or a published eCQM) already cover the clinical data | Minor |
| New value sets or a design decision about which data counts | Moderate |
| No structured equivalent (after the checks above) | Major |

## One Finding per Distinct Issue

Points add up, so **each distinct issue is recorded once**. If the same issue appears in
several places in the spec, record one finding with several evidence items. Don't split
it into several findings, and don't record it under two criteria.

## Score

The score places each measure in an **effort class** and ranks it within that class
([ADR-0013](../docs/adr/0013-effort-class-and-workload-score.md)).

```text
class     = the band named by the most serious C1–C4 finding
workload  = sum of severity points over the C1–C4 findings
overall   = class max − class width × min(1, workload ÷ 150), rounded half up
flags     = major C5 findings, reported with the score
blockedBy = severe C5 findings; the measure is listed apart as blocked
```

| Most serious C1–C4 finding | Class | Range |
| --- | --- | --- |
| None, trivial or minor | High feasibility | 80–100 |
| Moderate | Moderate feasibility | 60–79 |
| Major | Low feasibility | 40–59 |
| Severe | Not feasible without significant change | 0–39 |

- **Range:** 0 = impossible, 100 = trivial / automatic.
- **The score is technical effort only:** how hard the measure is to convert. Only the
  technical criteria, C1–C4 (terminology, data model, CQL, MADiE), count.
- **Class** is what kind of work the conversion is, set by the most serious C1–C4 finding.
- **Workload** is how much work there is. The severity points in the table above are
  summed over the C1–C4 findings. More work places the measure lower within its class,
  and a workload of 150 or more places it at the bottom.
- **C5 findings are non-technical** and never change the score:
  - **Major** C5 findings, such as licensing or data usually held outside the EHR, are
    listed as **flags** next to the score.
  - **Severe** C5 findings mean a non-technical issue stops the conversion going ahead,
    such as a licence that forbids eCQM use or data no EHR holds. The measure is
    **blocked**: it keeps its technical score, but the summary report
    (`reports/summary.md`) lists it in a separate section.
- **Per-criterion sub-scores** show where the work lies:
  `max(0, 100 − sum of points for that criterion's findings)`, capped at 39 if the
  criterion has a severe finding. They don't feed the overall score.

## Confidence

Each finding also states how it was established:

| Confidence | Meaning |
| --- | --- |
| `verified` | Checked against an authoritative source: a VSAC lookup, the US Quality Core 0.5.0 definitions, MADiE behavior, or a published eCQM |
| `inferred` | Follows from reading the spec with domain knowledge, but not checked against a source |
| `unverified` | Could not be checked (e.g., VSAC unavailable during the run) and needs confirming |

Confidence does not change the score. Reports list all `unverified` findings under
**Items to verify**.
