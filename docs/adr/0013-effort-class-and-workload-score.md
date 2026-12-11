# ADR-0013: Score by Effort Class and Workload

- **Status:** Accepted. Replaces the overall-score formula in ADR-0012. The workload
  scale (150) is a starting value, to be calibrated after the full run.
- **Date:** 2026-12-11 (revised the same day: C5 removed from the score, blocked measures
  added, sub-score cap set to 39)

## Context

The 0–100 score measures **how hard a measure is to convert to a FHIR eCQM**. Its main
use is to sort the 134 MIPS CQMs into effort classes for the conversion work (AI-assisted
conversion, human review, steward approval) and to rank measures within each class. It
must be easy to explain to AIR: anyone should be able to see why a measure got its
number.

[ADR-0012](0012-overall-score-is-mean-of-criteria.md) averaged the five criterion
sub-scores. On the five pilot measures this diluted the serious findings. A major finding
moved the overall score by only 3 points, so measure 052, with two major findings, scored
74, close to "High feasibility". All five pilot measures fell between 74 and 84.

An alternative was reviewed: the class set by the worst finding, then multiplicative
decay inside each criterion and the mean sub-score mapped into the class range. On the
pilot it put all five measures at 52 or 53, so it no longer told them apart. Its
calculation was also hard to explain, and its decay values gave almost the same numbers
as simple subtraction.

C5 ("Other concerns") raised a separate question. Its checks (licensed instruments, data
usually held outside the EHR, attestation, changed intent) are real concerns for CMS and
AIR, and showing them is part of the value of the assessment. But they are
**non-technical**: a copyright notice doesn't make the CQL harder to write, and data held
in a vendor portal doesn't change the conversion work. Counting them in the score would
mix "how hard is the conversion" with "will the measure be usable", and one licensing
finding could move an otherwise moderate conversion into "Low feasibility".

## Decision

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

- **The score is technical effort only.** C1–C4 (terminology, data model, CQL, MADiE)
  are the technical criteria. C5 holds the non-technical concerns, and C5 findings never
  change the score. A technical issue always belongs in C1–C4, never in C5.
- **Class: what kind of work it is.** The most serious C1–C4 finding decides it. Nothing
  else can lift a measure out of that class or push it into a lower one.
- **Workload: how much work it is.** Severity points are unchanged from ADR-0008
  (trivial 1, minor 3, moderate 8, major 15, severe 30), summed over the C1–C4 findings.
  More work places the measure lower within its class. A workload of 150 or more places
  it at the bottom of its class.
- **Flags: what else AIR and CMS need to know.** Major C5 findings, such as "instrument
  needs a licence" or "data usually held outside the EHR", are listed next to the score.
- **Blocked measures are a special exception.** A severe C5 finding means a non-technical
  issue stops the conversion going ahead, for example a licence that forbids use in an
  eCQM, or data that no EHR holds. The measure keeps its technical score, but the summary
  report lists it in its own section, "Blocked by Non-Technical Issues", apart from the
  ranked measures. Its own report says it is blocked and why.
- **Sub-scores** for C1–C5 use the ADR-0008 formula and show where the work lies. The cap
  for a criterion with a severe finding is **39**, the top of the "Not feasible" band
  (ADR-0008 used 40). Sub-scores don't feed the overall score.
- **Reported with each score:** the class, the findings that set it (`classSetBy`), the
  workload, the flags and `blockedBy`. In `reports/summary.csv` these are columns, which
  gives readers an alternative to the single number. `reports/summary.md` is the roll-up
  report: ranked measures, blocked measures, and measures with no specification.
- The settings are in [`rubric/scoring.json`](../../rubric/scoring.json):
  `classBySeverity`, `scoredCriteria`, `workloadScale`, `flags`, `blocking` and
  `severeCap`.

The explanation for AIR is three sentences. The class comes from the most serious
technical issue. Within the class, more technical work puts the measure lower.
Non-technical concerns are listed with the score, and measures they block are listed
separately.

## Worked Examples

| Measure (pilot) | Set by | Workload (C1–C4) | Calculation | Overall | Flags |
| --- | --- | --- | --- | --- | --- |
| 279 | moderate (8 findings) | 79 | 79 − 19 × 79/150 = 68.99 | 69 | adherence data outside the EHR |
| 398 | moderate (8 findings) | 77 | 79 − 19 × 77/150 = 69.25 | 69 | copyrighted instruments |
| 277 | C3-01 major | 63 | 59 − 19 × 63/150 = 51.02 | 51 | sleep-study data capture |
| 503 | C3-01 major | 85 | 59 − 19 × 85/150 = 48.23 | 48 | PAM licence, PAM data capture |
| 052 | C3-01 major | 105 | 59 − 19 × 105/150 = 45.70 | 46 | spirometry data capture |

| Findings | Class | Workload | Overall | Listed as |
| --- | --- | --- | --- | --- |
| None | High | 0 | 100 | ranked |
| 1 moderate | Moderate | 8 | 78 | ranked |
| 1 major | Low | 15 | 57 | ranked |
| 1 severe | Not feasible | 30 | 31 | ranked |
| 2 severe | Not feasible | 60 | 23 | ranked |
| 1 minor, plus 1 major in C5 | High | 3 | 100 | ranked, flagged |
| 1 minor, plus 1 severe in C5 | High | 3 | 100 | **blocked** |

## Alternatives Considered

- **Keep the mean of sub-scores (ADR-0012).** Serious findings are diluted, as above.
- **Class plus multiplicative decay, with the mean sub-score mapped into the class.** Five
  pilot measures scored 52–53, so it didn't rank them, and it is hard to explain.
- **Let C5 set the class.** 279 and 398 would be "Low" (about 46 and 45) because of data
  location and copyright, which aren't conversion effort.
- **Let C5 add to the workload but not set the class.** Briefly adopted. Rejected
  because non-technical concerns still changed the effort score.
- **Let a severe C5 finding drop the measure to 0–39.** It would make a blocked measure
  look technically hard, which it may not be. Listing it separately says what is actually
  wrong.
- **Report class and workload only, with no 0–100 number.** Easiest to defend, but AIR
  asked for a 0–100 score. Both are reported instead.

## Consequences

- **One finding's severity can move a measure by a whole class**, about 20 points. The
  findings that set the class are named in every report, and the `/assess` reviewer must
  confirm each of them explicitly, as well as every severe C5 finding.
- **C5 must stay non-technical.** Assessors put technical issues in C1–C4. Reviewers
  check that nothing technical is hidden in C5, where it would not count.
- **Severe in C5 means the conversion can't go ahead**, not "very inconvenient". Use it
  only for a real stop, such as a licence that forbids eCQM use or data that doesn't exist
  in any EHR.
- Scores within a class depend on `workloadScale`. On the pilot the largest C1–C4
  workload is 105. After the full run, check how many measures reach 150 (the bottom of
  their class) and adjust the scale with a new ADR if more than a few do.
- Every report scored under ADR-0012 is re-scored with `scripts/score.py`.
