# ADR-0012: The Overall Score Is the Mean of the Criterion Sub-Scores

- **Status:** Superseded by [ADR-0013](0013-effort-class-and-workload-score.md).
  It replaced the overall-score formula in ADR-0008.
- **Date:** 2026-12-10

## Context

[ADR-0008](0008-scoring-design.md) calculated the overall score the same way as each
criterion's sub-score: start at 100 and subtract a deduction for **every** finding in the
report.

The first pilot measure, 052, showed the problem. It had 20 findings and no severe ones,
and its sub-scores were reasonable:

| C1 | C2 | C3 | C4 | C5 | Overall (ADR-0008) |
| --- | --- | --- | --- | --- | --- |
| 72 | 80 | 53 | 90 | 77 | **0** |

The deductions added up to 128 points, so the overall score was 0, "Not feasible without
significant change". That doesn't match the findings: most of the work is routine, with
two real problems. Any measure with about 13 moderate findings would score 0 however
routine they are, and larger specs (503 is three times the size of 052) have more
findings simply because they have more content. The overall score measured the length
of the spec more than the difficulty of converting it.

## Decision

```text
sub-score(Ck) = max(0, 100 − sum of deductions for Ck's findings)
                capped at 40 if Ck has a Severe finding
overall       = mean of the five sub-scores, rounded half up
                capped at 40 if any finding is Severe
```

- **Sub-scores are unchanged** from ADR-0008: same deductions, same per-criterion cap.
- **The overall score is the plain mean** of C1–C5. All criteria count equally, as in
  ADR-0008 (no weights).
- **The severe cap still applies to the overall score.** One blocker in any criterion
  keeps the measure at 40 or below.
- **Rounding** is half up to a whole number. With five criteria a tie can't occur, but
  the rule is set for any number of criteria.
- `rubric/scoring.json` is unchanged. The formula is in `scripts/feasibility/scoring.py`.

## Worked Examples

| Sub-scores (C1–C5) | Calculation | Overall | Band |
| --- | --- | --- | --- |
| 72, 80, 53, 90, 77 (measure 052) | 372 / 5 = 74.4 | 74 | Moderate |
| 100, 100, 0, 100, 100 (all findings in C3) | 400 / 5 | 80 | High |
| 94, 100, 40, 100, 100 (C3 has a Severe) | 434 / 5 = 86.8, capped | 40 | Low |
| 40, 40, 40, 40, 40 (4 major in each) | 200 / 5 | 40 | Low |

## Alternatives Considered

- **Keep summing, with smaller deductions.** The smallest change, but larger measures
  still drift towards 0 as findings pile up. It only moves the problem.
- **The lowest sub-score.** Easy to explain, but it ignores the other four criteria, and
  one moderate-heavy criterion decides the band.
- **A weighted mean** (e.g. terminology and CQL counting more). There's no evidence yet
  for weights. They can be added after the pilot is compared with expert judgment.

## Consequences

- The overall score no longer falls to 0 because a spec is long. It reflects how hard
  each area is.
- **Difficulty in one criterion is diluted.** If every finding is in one criterion and
  none is severe, the overall score can't drop below 80 ("High"), even when that
  criterion is at 0. The per-criterion sub-scores and the severe cap guard against this:
  summaries show the sub-scores next to the overall score, and anything that truly blocks
  conversion must be marked Severe. The pilot calibration should check whether this
  happens in practice.
- "One finding per distinct issue" still matters: deductions still add up within each
  criterion.
- Every report scored under ADR-0008 must be re-scored with `scripts/score.py`.
