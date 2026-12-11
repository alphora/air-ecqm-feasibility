# ADR-0013: Score by Effort Class and Workload

- **Status:** Accepted. Replaces the overall-score formula in ADR-0012. The workload
  scale (150) is a starting value, to be calibrated after the full run.
- **Date:** 2026-12-11

## Context

The main use of the 0–100 score is to sort the 134 MIPS CQMs into **effort classes** for
the conversion work (AI-assisted conversion, human review, steward approval) and to rank
measures within each class. The score must be easy to explain to AIR: anyone should be
able to see why a measure got its number.

[ADR-0012](0012-overall-score-is-mean-of-criteria.md) averaged the five criterion
sub-scores. On the five pilot measures this diluted the serious findings. A major finding
moved the overall score by only 3 points, so measure 052, with two major findings, scored
74, close to "High feasibility". All five pilot measures fell between 74 and 84, and the
overall score said less about each measure than its C3 or C5 sub-score did.

An alternative was reviewed: the class set by the worst finding, then multiplicative
decay inside each criterion and the mean sub-score mapped into the class range. On the
pilot it put all five measures at 52 or 53, so it no longer told them apart. Its
calculation was also hard to explain, and its decay values gave almost the same numbers
as simple subtraction.

C5 ("Other concerns") raised a separate question. Its additional checks (licensed
instruments, data usually held outside the EHR, attestation, changed intent) are real
risks for CMS and AIR. But they are mostly about **putting the converted measure into
use**, not about the conversion work. For example, a copyright notice doesn't make CQL
harder to write. If C5 could set the class, one licensing finding would move an
otherwise moderate conversion into "Low feasibility".

## Decision

```text
class    = the band named by the most serious C1–C4 finding
workload = sum of severity points over all findings, C1–C5
overall  = class max − class width × min(1, workload ÷ 150), rounded half up
flags    = C5 findings of major severity or above, reported with the score
```

| Most serious C1–C4 finding | Class | Range |
| --- | --- | --- |
| None, trivial or minor | High feasibility | 80–100 |
| Moderate | Moderate feasibility | 60–79 |
| Major | Low feasibility | 40–59 |
| Severe | Not feasible without significant change | 0–39 |

- **Class: what kind of work it is.** The most serious technical issue (terminology, data
  model, CQL or MADiE) decides it. Nothing else can lift a measure out of that class or
  push it into a lower one.
- **Workload: how much work it is.** Severity points are unchanged from ADR-0008:
  trivial 1, minor 3, moderate 8, major 15, severe 30. They are summed over every
  finding, including C5. More work places the measure lower within its class. A workload
  of 150 or more places it at the bottom of its class.
- **Flags: what else AIR and CMS need to know.** C5 findings of major or severe severity
  are listed next to the score, for example "instrument needs a licence" or "data
  usually held outside the EHR". They add to the workload but don't set the class.
- **Sub-scores** for C1–C5 are unchanged from ADR-0008. They show where the work lies.
- **Reported with each score:** the class, the findings that set it (`classSetBy`), the
  workload and the flags. Together these are the alternative scoring for readers who
  prefer them to a single number.
- The numbers are in [`rubric/scoring.json`](../../rubric/scoring.json):
  `classBySeverity`, `classCriteria`, `workloadScale` and `flags`.

The explanation for AIR is two sentences. The class comes from the most serious technical
issue. Within the class, more total work puts the measure lower, and other concerns are
listed with the score.

## Worked Examples

| Measure (pilot) | Set by | Workload | Calculation | Overall | Flags |
| --- | --- | --- | --- | --- | --- |
| 279 | C1–C4 moderate | 103 | 79 − 19 × 103/150 = 65.95 | 66 | adherence data outside the EHR |
| 398 | C1–C4 moderate | 108 | 79 − 19 × 108/150 = 65.32 | 65 | copyrighted instruments |
| 277 | C3 major | 81 | 59 − 19 × 81/150 = 48.74 | 49 | sleep-study data capture |
| 503 | C3 major | 116 | 59 − 19 × 116/150 = 44.31 | 44 | PAM licence, PAM data capture |
| 052 | C3 major | 128 | 59 − 19 × 128/150 = 42.79 | 43 | spirometry data capture |

| Findings | Class | Workload | Overall |
| --- | --- | --- | --- |
| None | High | 0 | 100 |
| 1 moderate | Moderate | 8 | 78 |
| 1 major | Low | 15 | 57 |
| 1 major in C5 only | High (flagged) | 15 | 98 |
| 1 severe | Not feasible | 30 | 31 |
| 2 severe | Not feasible | 60 | 23 |

## Alternatives Considered

- **Keep the mean of sub-scores (ADR-0012).** Serious findings are diluted, as above.
- **Class plus multiplicative decay, with the mean sub-score mapped into the class.** Five
  pilot measures scored 52–53, so it didn't rank them, and it is hard to explain.
- **Let C5 set the class too.** 279 and 398 would be "Low" (about 46 and 45) because of
  data location and copyright, which aren't conversion effort.
- **Leave C5 out of the score entirely.** Cleaner, but the C5 work (permissions, data
  availability) is real and would then not count at all.
- **Report class and workload only, with no 0–100 number.** Easiest to defend, but AIR
  asked for a 0–100 score. Both are reported instead.

## Consequences

- **One finding's severity can move a measure by a whole class**, about 20 points. The
  findings that set the class are named in every report, and the `/assess` reviewer must
  confirm each of them explicitly.
- Scores within a class depend on `workloadScale`. 150 spreads the pilot measures across
  their classes. After the full run, check the spread of workloads and adjust it, with a
  new ADR.
- A measure whose only serious issues are in C5 stays in its C1–C4 class and is flagged.
  Summaries must show the flags next to the score, not just the number.
- Every report scored under ADR-0012 is re-scored with `scripts/score.py`.
