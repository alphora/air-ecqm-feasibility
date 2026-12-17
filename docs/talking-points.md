# Talking Points: The Strategy Behind This Tool

Speaking notes for a 3–5 minute walkthrough to a small team, technical and non-technical.
Section timings are a guide, not a script.

## 1. The question we're answering

- CMS and AIR need to know which of the ~134 MIPS CQMs under review can become FHIR eCQMs —
  CQL against **US Quality Core 0.5.0**, authored in **MADiE 4.2.3** — and how much work each
  one is.
- Answering that by hand is a specialist reading a 20-page spec, checking VSAC, checking
  profiles, checking tooling. This repository does that pass with AI, at a consistent standard,
  and leaves an auditable trail.
- Output per measure: a scored report with findings, evidence and page citations, plus a ranked
  roll-up in [`reports/summary.md`](../reports/summary.md).

## 2. The central design bet: the AI never picks the number

- The AI produces **findings only** — each with a criterion (C1–C5), a severity, evidence and a
  confidence label. [`scripts/score.py`](../scripts/score.py) computes the score from
  [`rubric/scoring.json`](../rubric/scoring.json) ([ADR-0004](adr/0004-scores-calculated-from-findings.md)).
- Why it matters: a score is reproducible and explainable. Nobody argues "why 69?" — they argue
  about one finding's severity, which is a conversation you can actually resolve.
- It also means a rubric change re-scores every existing report with one command, with no need to
  re-run the AI.

## 3. The score says two different things

- **Class** is what kind of work it is, set by the single most serious technical finding: High,
  Moderate, Low, or Not feasible without significant change.
- **Workload** is how much work there is — the sum of severity points — and it ranks measures
  *within* a class ([ADR-0013](adr/0013-effort-class-and-workload-score.md)).
- Deliberate split: **C5 "other concerns" is non-technical and never scored.** A copyright on an
  instrument doesn't make the CQL harder to write. Those surface as **flags**, or as **blocked**
  if they stop the conversion outright. This keeps "how hard is it" separate from "is it usable
  at all".

## 4. Evidence over model memory

- Terminology findings come from **real VSAC lookups** per code, not from what the model thinks a
  value set contains ([`scripts/terminology.py`](../scripts/terminology.py)).
- Domain knowledge comes from **pinned, versioned plugin skills** — US Quality Core, CMS QMD
  patterns, MADiE, CQL — not from the model's training
  ([ADR-0011](adr/0011-depend-on-cqf-skills.md)). Pinning to a commit keeps runs reproducible.
- The hardest rule we added: a finding can only be **major** if the assessor actually checked
  three places — US Quality Core profiles, CMS QMD patterns, and the published eCQM's CQL — and
  came up empty. "I couldn't find a pattern" is not evidence that none exists.

## 5. Two-stage pipeline, cheap where it can be

- **`/extract`** transcribes the spec into structured JSON with page numbers. Pure transcription,
  no judgment, so it runs on a small model.
- **`/assess`** reasons over that extract against the rubric on a stronger model, with a separate
  reviewer pass.
- Separating transcription from judgment means a bad finding traces back to either a misread spec
  or a bad call, and we can tell which. It also lets a supervisor agent orchestrate the run while
  keeping its own context small — that is what makes 134 measures affordable.
- The human stays in the loop where it counts: anything that would move a measure's **class**
  stops and asks ([`docs/starter-prompt.md`](starter-prompt.md)).

## 6. The rubric is a living, versioned artifact

- AIR's five criteria are kept **verbatim**; our additions sit underneath, labelled separately
  ([ADR-0007](adr/0007-additional-checks-beyond-criteria.md)) — so results still line up with
  AIR's framework.
- Every rubric or scoring change needs a **new ADR**. Fourteen so far, two already superseded:
  that is the calibration loop working, not churn.
- The biggest learned refinement is **quality-data codes** (G-codes, CPT Category II, M-codes).
  Nearly every MIPS CQM leans on them, and replacing them with clinical data is expected work,
  not a crisis. We grade by what the replacement *needs*: a new value set the spec determines is
  minor; a genuine design decision about which patients count is moderate
  ([ADR-0014](adr/0014-design-decisions-and-direct-mappings.md)).

## 7. Where it stands

- Five pilot measures assessed end to end: all five Moderate feasibility, none blocked.
  Specification PDFs for 163 measures are committed and ready.
- Open calibration items, already flagged in the ADRs: the workload scale (150) and the severity
  point values are starting guesses, to be tuned after a full run.

## Frequently Asked Questions

- **Isn't this just the AI grading itself?** No. It reports findings with citations; the
  arithmetic and the banding are deterministic code.
- **What stops score drift between runs?** Pinned skill versions, pinned rubric values in one
  file, and an ADR for any change to them.
- **What's the human cost?** A review pass per measure, plus a decision whenever a review would
  change a measure's class.
