# ADR-0008: How the Scoring Scale Was Designed

- **Status:** Accepted. The values are starting values, to be calibrated after the pilot.
  Updated 2026-12-11: grading rules for major and for quality-data codes (see Update).
  The rule for quality-data codes is amended by
  [ADR-0014](0014-design-decisions-and-direct-mappings.md).
  The overall-score formula was replaced by
  [ADR-0012](0012-overall-score-is-mean-of-criteria.md) and then
  [ADR-0013](0013-effort-class-and-workload-score.md). The severity points, sub-scores
  and bands stand; ADR-0013 sets the sub-score cap to 39.
- **Date:** 2026-12-10

## Context

AIR asked for two outputs per measure:

- an overall feasibility score from **0** (impossible) to **100** (trivial / automatic)
- issues for each criterion, graded from **trivial to severe**

AIR did not define how issues turn into a score.
[ADR-0004](0004-scores-calculated-from-findings.md) decided that a script calculates
the score from the findings. This ADR records how the formula and its numbers were
chosen.

The values are **judgment-based starting values**. They have not yet been calibrated
against expert assessments.

## Decision

### Start at 100 and deduct per finding

```text
overall = max(0, 100 − sum of deductions for all findings)
if any finding is Severe: overall = min(overall, 40)
```

AIR defined 100 as "trivial / automatic". So a measure with no issues scores 100, and
each issue moves it towards 0. This keeps the score easy to explain: every lost point
can be traced to a specific finding.

### Five severity levels with increasing deductions

| Severity | Deduction | Reasoning |
| --- | --- | --- |
| Trivial | 1 | Barely affects the score, but many trivial issues still add up |
| Minor | 3 | About three trivial issues |
| Moderate | 8 | About three minor issues; needs a real design decision |
| Major | 15 | About two moderate issues; no existing pattern to follow |
| Severe | 30 | About two major issues; blocks faithful conversion |

Each level costs roughly two to three times the one below it, so one serious issue
outweighs several small ones. A measure with many small, well-understood issues still
scores higher than one with a single real obstacle.

The five levels follow AIR's "trivial to severe" range. Five levels are enough to
separate mechanical work, routine work, design decisions, new territory and blockers,
while staying few enough to assign consistently.

### A Severe finding caps the score at 40

Without a cap, a measure with one blocker and nothing else would score 70 ("moderate
feasibility"), which would mislead. With the cap, any Severe finding keeps the score at
40 or below. That is the bottom of the "Low feasibility" band. (ADR-0013 later set the
cap to 39, the top of the "Not feasible" band.)

### Bands for summaries

| Score | Band |
| --- | --- |
| 80–100 | High feasibility |
| 60–79 | Moderate feasibility |
| 40–59 | Low feasibility |
| 0–39 | Not feasible without significant change |

The bands are labels for plain-language summaries. They do not change the score.

### No weighting between criteria

All five criteria count equally. How much a finding matters is expressed by its
severity, not by its criterion. There was no evidence yet to justify weights, such as
counting terminology issues more heavily than tooling issues.

### Per-criterion sub-scores

Each criterion (C1–C5) gets a sub-score using the same formula over its findings only.
This shows where a measure's difficulty lies, for example a high C2 score with a low C1
score.

### One finding per distinct issue

Deductions add up, so splitting one issue into several findings would lower the score
unfairly. **Each distinct issue is one finding.** If the same issue appears in several
places in the spec (e.g., the same G-code in numerator and denominator), it is one
finding with several evidence items.

## Worked Examples

| Findings | Calculation | Score | Band |
| --- | --- | --- | --- |
| 2 minor, 1 moderate | 100 − 6 − 8 | 86 | High |
| 3 minor, 2 moderate, 1 major | 100 − 9 − 16 − 15 | 60 | Moderate |
| 1 severe, 2 minor | 100 − 30 − 6 = 64, capped | 40 | Low |
| 2 severe, 2 major | 100 − 60 − 30 = 10 | 10 | Not feasible |

## Alternatives Considered

- **The AI assigns the score.** Rejected in [ADR-0004](0004-scores-calculated-from-findings.md).
- **Average per-criterion ratings** (e.g., rate each criterion 1–5, then average). This is
  simpler, but it hides individual issues and can't be traced back to evidence.
- **Equal deductions per finding.** A blocker would cost the same as a cosmetic issue.
- **No cap.** A single blocker could leave a measure in the "moderate" band, as above.
- **Weighted criteria.** Deferred until the pilot provides evidence for weights.

## Consequences

- Every score can be recomputed and explained from its findings.
- The score depends on assigning severities consistently, and on following the "one
  finding per distinct issue" rule. Both are in the rubric so the AI and human reviewers
  apply them the same way.
- The numbers are kept in [`rubric/scoring.json`](../../rubric/scoring.json). After the
  pilot they will be compared with expert judgment of the same measures and adjusted.
  Any change is recorded in a new ADR, and affected reports are re-scored.

## Update (2026-12-11): Grading Rules for Major and for Quality-Data Codes

A 9-measure test run showed two problems with how severities were assigned. The severity
points and levels are unchanged. The rules for choosing a level are now sharper.

- **Major was applied inconsistently.** Reviewers changed the class-setting grade on
  four of the nine measures, almost always from major to moderate, because a known
  pattern existed that the assessor hadn't checked. Major is now limited to two cases.
  **No home:** three recorded checks come up empty (US Quality Core profiles and
  elements, the CMS QMD pattern pages, any published eCQM for the measure) and the data
  needs new EHR capture. **Changed meaning:** the data has a home, but the only faithful
  CQL counts a materially different set of patients or events. Data that exists but is
  often held outside the EHR is a C5 flag instead, and "no code exists" alone is
  moderate. (A first draft capped every finding with a home at moderate, which made the
  changed-meaning case unreachable; a retest of measure 357 exposed it.)
- **Replacing quality-data codes capped every measure at Moderate.** Every MIPS CQM
  uses quality-data codes, and replacing them was nearly always graded moderate, so no
  measure could reach the High class. Even the four controls that already exist as
  eCQMs scored Moderate. A replacement is now **minor** when published value sets
  already cover the clinical data, and moderate only when new value sets or a design
  decision are needed.

The rules are in `rubric/severity-and-scoring.md` (Grading Rules), `rubric/criteria.md`
(C1) and the `/assess` brief. Reports assessed before this update are re-checked or
re-assessed before their scores are compared with new ones.
