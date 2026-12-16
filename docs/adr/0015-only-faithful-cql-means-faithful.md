# ADR-0015: "The Only Faithful CQL" Is Judged Against the Model, Not Against Capture Today

- **Status:** Accepted. Clarifies the changed-meaning route added to
  `rubric/severity-and-scoring.md` in commit a6f2627 and the Grading Rules in
  [ADR-0008](0008-scoring-design.md) (Update, 2026-12-11). Severity levels, points and the
  score formula ([ADR-0013](0013-effort-class-and-workload-score.md)) are unchanged.
- **Date:** 2026-12-16

## Context

A C1–C4 finding is major by one of two routes. The second, **changed meaning**, reads:

> even though the data has a home, **the only faithful CQL** counts a materially different
> set of patients or events than the spec.

"Only" carries two readings, and they disagree whenever data has a home in US Quality Core
but is rarely captured as structured data:

- **Only faithful.** Does *a* faithful CQL exist? If a profile and element can hold what
  the spec describes, a faithful expression exists, the route fails, and the finding is
  moderate at most. How often EHRs populate that element is a separate, non-technical
  question.
- **Only implementable.** Does the CQL anyone would actually run count the right set? If
  the faithful route reads an element nobody populates, the realistic implementation is
  the lossy one, so meaning changes in practice and the finding is major.

Measure 398 (Optimal Asthma Control) forced the question. Numerator component 2 counts
asthma ED visits and overnight stays in the last 12 months from "the patient's submitted
values". `398-C2-02` records two homes that count different events: patient-reported counts
as Simple Observation or Observation Screening Assessment, which is what the spec describes
and includes visits at any facility; or counts derived from Encounter resources, which sees
only what the reporting EHR holds. Both have a profile and a published cms-qmd pattern.
Neither is reliably captured today.

The two readings are 21 points apart on the same finding, recomputed with
`rubric/scoring.json` and `scripts/feasibility/scoring.py`:

| Reading | `398-C2-02` | Workload | Overall |
| --- | --- | --- | --- |
| Only faithful | Moderate | 73 | **70, Moderate feasibility** |
| Only implementable | Major | 80 | **49, Low feasibility** |

398 was first left major at 48/Low on 2026-12-16, then re-assessed cold later the same day
against the current rubric. The re-assessment and an independent review both read it as
*only faithful* and graded it moderate, and the moderate grade was accepted and committed.
Measure 277 had gone the same way earlier that day for a different reason (1a9f86b).

The reading has now flipped once and the rubric sentence still permits both, so the next
measure with patient-reported data re-opens the same fork. This ADR settles it.

## Decision

### 1. Faithful Means Faithful to the Model, Not Populated in Practice

For the changed-meaning route, ask one question:

> Is there a US Quality Core 0.5.0 profile and element that can hold what the spec
> describes, such that CQL over it counts what the spec counts?

- **Yes:** the changed-meaning route **fails**, whatever the capture rate. The finding is
  moderate at most, even when the faithful route needs data no EHR records today, and even
  when the implementation anyone would realistically build uses a lossier source.
- **No**, because every representation the model offers counts a materially different set:
  the route **holds** and the finding is major. Say what the spec counts, what the CQL
  would count, and why the difference is material.

Capture is not part of the test. A measure whose faithful route is rarely populated is
technically convertible and practically hard, and those are scored in different places.

### 2. The Two Routes Do Not Compose

Data that has a home but is not captured today satisfies neither route, so it is not major:

- **No home** already requires *both* that all three checks come back empty *and* that the
  data needs new EHR capture. A home found by check 1 or check 2 ends that route.
- **Changed meaning** requires a home. Under decision 1, a home that can hold the spec's
  concept ends that route too.

So the capture gap cannot be carried from the failed first route into the second. This is
the existing rule "data that exists but is often held outside the EHR is a C5 flag", stated
as a bar on combining the routes.

### 3. A Choice Between Homes Is a Design Decision

When two profiles can each hold the data but count different sets, and at least one is
faithful to the spec, the finding records the choice and the steward sign-off it needs. It
is **moderate** under the existing rule that a design decision with a known pattern is
moderate. Changed meaning needs *every* available route to miscount, not one of them.

### 4. The Capture Gap Is Recorded as a C5 Flag

The gap is not dropped, it is moved. A measure that depends on data the EHR rarely holds
gets a major C5 finding, which `score.py` reports as a flag beside the score and never adds
to workload. In 398 this is `398-C5-03`. A report that grades a C1–C4 finding moderate on
these grounds **must** carry the matching C5 flag; the reviewer checks for it.

## Alternatives Considered

- **Read "only" as "only implementable".** It tracks what a conversion would really deliver,
  and it is the reading that put 398 at 48/Low. Rejected on three grounds. It makes the
  technical score depend on EHR capture rates, which no step of this pipeline measures and
  which vary by vendor, site and year, so the grade would not be reproducible from the spec
  and the model. It duplicates C5, which exists precisely to carry non-technical risk
  without touching the score. And it would make most patient-reported measures major on a
  judgement about adoption rather than about conversion, re-creating the over-grading that
  the Update to ADR-0008 tightened the major rule to stop.
- **Make low capture its own third route to major.** Honest about where the difficulty is,
  but it needs a capture threshold and a source for it. Neither exists here, and inventing
  one would be the same unmeasured judgement with a number attached.
- **Decide per measure and record the reasoning each time.** This is what produced the flip
  on 398 in a single day, at the cost of a full re-assessment.
- **Add a severity between moderate and major.** A new level changes the points table, the
  class bands and every existing report, for one distinction that C5 flags already carry.
- **Leave the wording unsettled until more measures are assessed.** This was the position
  until now. It was tenable while the precedent lived in session memory; with memory off
  (`autoMemoryEnabled: false`), an unsettled rule means the fork re-opens on every run.

## Consequences

- **Rubric text changed with this ADR:**
  - `rubric/severity-and-scoring.md`: the changed-meaning bullet states the test, the two
    routes are said not to compose, and the choice-between-homes case is named as moderate.
  - `.claude/commands/assess.md`: the same clarification in the assessor brief, and a
    reviewer check that a moderate grade resting on this rule carries a C5 flag.
- **No score changes.** The committed reports already follow this reading: 398 at 70 with
  `398-C2-02` moderate, 277 at 73, and 052, 279 and 503 have no C1–C4 major. Nothing is
  re-scored and no report is re-opened.
- **No schema or code change.** Severity values, points, bands and the formula are
  untouched, so `scripts/feasibility/scoring.py` and `rubric/scoring.json` are unchanged.
- **Major gets rarer in C1–C4, and the C5 flag carries more.** All five pilot measures now
  sit in Moderate at 69–73. A reader who looks only at the score will not see that 398
  depends on data most EHRs do not hold; only the flag says so. Flags must stay visible in
  `reports/summary.md` and in each report's header.
- **The pilot no longer exercises the Low band.** With no C1–C4 major left in the five
  measures, the band separates nothing and only the workload ranking distinguishes them.
  That is evidence for the workload-scale calibration left open by ADR-0013, and it is a
  reason to assess measures outside the pilot before calibrating.
- **"Materially different" still needs judgement.** This ADR settles which question to ask,
  not how large a difference has to be. The reviewer still confirms every class-setting
  grade.
- **Not decided here:** whether a faithful route that requires a code that does not yet
  exist (so the LOINC question codes in `398-C1-05`) counts as a home. It was graded
  moderate under the existing rule that "no code exists" alone is moderate, which this ADR
  does not disturb.
