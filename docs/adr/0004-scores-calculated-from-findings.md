# ADR-0004: Calculate Scores from Findings, Not by the AI

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

Each measure needs an overall feasibility score from 0 (impossible) to 100
(trivial / automatic). If the AI chose the number directly, the same measure could get
different scores on different runs. Nobody could explain why a measure scored 62 rather
than 70, and scores couldn't be compared fairly across measures.

## Decision

The AI produces **findings only**. Each finding has a criterion (C1–C5), a severity and
evidence. A script calculates the score from the findings, using the values in
[`rubric/scoring.json`](../../rubric/scoring.json):

```text
overall = max(0, 100 − sum of deductions for all findings)
if any finding is Severe: overall = min(overall, 40)
```

Per-criterion sub-scores use the same formula over each criterion's findings.
[ADR-0012](0012-overall-score-is-mean-of-criteria.md) later changed the overall score to
the mean of the sub-scores. Full details are in
[`rubric/severity-and-scoring.md`](../../rubric/severity-and-scoring.md).

## Alternatives Considered

- **The AI assigns the score.** Simplest, but not repeatable or explainable.
- **Weighted criteria** (e.g., terminology counts twice as much as tooling). There was no
  basis yet for choosing weights. Severity already captures how much a finding matters.

## Consequences

- Any score can be recomputed and explained from its findings.
- Disagreement about a score becomes disagreement about a specific finding or its
  severity, which is easier to resolve.
- The deductions and cap are starting values. Changing them changes every score, so
  they live in one file and changes are recorded.
- Severity must be assigned consistently. The severity definitions and examples in the
  rubric are what keep it consistent.
