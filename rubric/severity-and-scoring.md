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
([ADR-0008](../docs/adr/0008-scoring-design.md), Update), and from two runs of measure 052
on 2026-12-14 ([ADR-0014](../docs/adr/0014-design-decisions-and-direct-mappings.md)).

### When a Finding Is Major

A C1–C4 finding is **major** in one of two cases, and in no other:

- **No home:** all three checks below find nothing, and the data would need new EHR
  data capture (it isn't recorded as structured data anywhere today).
- **Changed meaning:** even though the data has a home, the only faithful CQL counts a
  materially different set of patients or events than the spec. For example, a coded
  diagnosis standing in for clinical surveillance criteria that find most cases another
  way. Say what the spec counts, what the CQL would count, and why the difference is
  material.

**Faithful is judged against the model, not against what EHRs capture today**
([ADR-0015](../docs/adr/0015-only-faithful-cql-means-faithful.md)). Ask: is there a profile
and element that can hold what the spec describes, such that CQL over it counts what the
spec counts? If yes, changed meaning **fails** whatever the capture rate, even when the
faithful route needs data no EHR records today and the implementation anyone would really
build is lossier. It holds only when *every* representation the model offers miscounts.

- **The two routes don't compose.** No home already needs all three checks empty *and* new
  EHR capture, so a home found by check 1 or 2 ends it; changed meaning needs a home, and
  a home that fits the spec's concept ends that one. Data with a home but no capture is
  therefore not major by either route. Record the gap as a major C5 flag, and say in the
  C1–C4 finding which flag carries it.
- **A choice between homes is a design decision.** When two profiles can each hold the data
  but count different sets, and at least one is faithful, the finding records the choice
  and the steward sign-off: moderate.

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
expected in every conversion. Grade it by what the replacement needs. A design decision,
not a new value set, is what makes it moderate:

| Replacement needs | Severity |
| --- | --- |
| Active published value sets (VSAC, eCQM release or a published eCQM) already cover the clinical data | Minor |
| A new value set whose codes the spec determines | Minor |
| A design decision about which data counts, with or without a new value set | Moderate |
| No structured equivalent (after the checks above) | Major |

- **Cover** means an **active** value set whose codes match the clinical data. A retired
  value set covers nothing, though it can seed a new one. Check the status with
  `uv run python scripts/vsac.py valueset <oid>`. Taking out codes that plainly don't match
  the spec's concept, such as "FEV1/FVC percent change" in an FEV1/FVC value set, is
  authoring, not a design decision.
- **A design decision** is needed when the spec doesn't determine which codes or data
  count, so the conversion must choose between readings that count different patients and
  the steward should sign off. Signs: the spec gives only examples ("e.g.", "such as"),
  leaves a parameter open (pre- or post-bronchodilator results, which drug classes count),
  or names a concept that published value sets define differently.
- **Not a design decision:** the spec lists the codes (even if it allows others that "meet
  the intent"), or names a concept that maps one-to-one to codes, such as a telehealth
  encounter to the virtual encounter class.

The same test applies outside quality-data codes: authoring a value set from codes the
spec lists is minor, the example in the severity table above.

## One Finding per Distinct Issue

Points add up, so **each distinct issue is recorded once**. If the same issue appears in
several places in the spec, record one finding with several evidence items. Don't split
it into several findings, and don't record it under two criteria.

A design decision is one issue too. Record it once, under its owner: which codes count
belongs to the C1 finding that replaces the quality-data code, which profile or source
holds the data belongs to C2, and timing, thresholds and how values are compared belong to
C3. For example, choosing pre- or post-bronchodilator spirometry results is a choice
between LOINC codes, so it belongs to C1.

## Direct Mappings Are Not Findings

Every data element is mapped to a US Quality Core 0.5.0 profile and element in the
report's data element table. A **direct** mapping is not a finding: it is recorded only in
that table, with status `mapped` and no finding ids. Direct includes the general-purpose
profiles where the QDM-to-US Quality Core mapping puts the QDM datatype, for example
Diagnostic Study, Performed to Observation Clinical Result, and Symptom to Simple
Observation.

Record a C2 finding only when an element needs more than a direct mapping: no suitable
profile, an extension, a negation profile, a choice between profiles that changes which
data counts, or an instrument or assessment result that needs LOINC-coded observations. A
criterion with no findings has a sub-score of 100.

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
