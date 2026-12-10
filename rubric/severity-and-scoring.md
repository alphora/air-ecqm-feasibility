# Severity and Scoring

Each finding gets a severity. The feasibility score is **calculated** from the findings
by a script; it is never chosen directly by the AI. Anyone can recompute a score from
the findings in a report.

The values below are in [`scoring.json`](scoring.json), which the scoring script reads.

## Severity Levels

| Severity | Meaning | Example | Deduction |
| --- | --- | --- | --- |
| Trivial | Mechanical work; no design decision needed | Code already in a published eCQM value set | 1 |
| Minor | Small, well-understood work | Author a new value set from codes in a VSAC code system | 3 |
| Moderate | Needs a design decision or reinterpretation, but a known pattern exists | Negation rationale handled with an existing negation profile | 8 |
| Major | No existing pattern; significant reinterpretation or new EHR data capture | A G-code that stands for a clinical judgment with no structured equivalent | 15 |
| Severe | Blocks faithful conversion with the current model, terminology or tooling | Required data element cannot be represented in US Quality Core 0.5.0 | 30 |

## One Finding per Distinct Issue

Deductions add up, so **each distinct issue is recorded once**. If the same issue
appears in several places in the spec, record one finding with several evidence items.
Don't split it into several findings.

## Score

```text
overall = max(0, 100 − sum of deductions for all findings)
if any finding is Severe: overall = min(overall, 40)
```

- **Range:** 0 = impossible, 100 = trivial / automatic.
- **Per-criterion sub-scores:** C1–C5 each get a sub-score, using the same formula over
  that criterion's findings only.
- **Bands** (for summaries only):

  | Score | Band |
  | --- | --- |
  | 80–100 | High feasibility |
  | 60–79 | Moderate feasibility |
  | 40–59 | Low feasibility |
  | 0–39 | Not feasible without significant change |

## Confidence

Each finding also states how it was established:

| Confidence | Meaning |
| --- | --- |
| `verified` | Checked against an authoritative source: a VSAC lookup, the US Quality Core 0.5.0 definitions, MADiE behavior, or a published eCQM |
| `inferred` | Follows from reading the spec with domain knowledge, but not checked against a source |
| `unverified` | Could not be checked (e.g., VSAC unavailable during the run) and needs confirming |

Confidence does not change the score. Reports list all `unverified` findings under
**Items to verify**.
