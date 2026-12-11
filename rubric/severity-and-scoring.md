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
| Major | No existing pattern; significant reinterpretation or new EHR data capture | A G-code that stands for a clinical judgment with no structured equivalent | 15 |
| Severe | Blocks faithful conversion with the current model, terminology or tooling | Required data element cannot be represented in US Quality Core 0.5.0 | 30 |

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
