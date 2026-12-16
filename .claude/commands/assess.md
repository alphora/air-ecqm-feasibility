---
description: Assess CQM-to-eCQM feasibility for measure(s) and write scored reports
argument-hint: <measure number(s), e.g. 052 277 | all>
---

# Assess Measure Feasibility

Assess each measure in `$ARGUMENTS` (`all` means every `reports/work/*-extract.json`) and
produce each measure's report folder, `reports/<n>-<short-name>/` with `<n>.json` and
`<n>.md`. Assessors write a new report as `reports/<n>.json`. `scripts/score.py` moves it
into its folder. To revise an existing report, edit it in its folder
(`reports/<n>-*/<n>.json`).

Read first: `rubric/criteria.md`, `rubric/severity-and-scoring.md`,
`rubric/report-format.md`, `rubric/report.schema.json`, and ADRs 0004, 0007, 0008,
0011, 0013 and 0014.

## 1. Preflight (stop on any failure)

1. `uv run python scripts/build_skill_kbs.py --check`: if it exits non-zero, stop and
   point the user to `docs/setup.md` (Build the skill knowledge bases).
2. Invoke the Skill tool with `fhir:usqualitycore`. It must load, and its base directory
   must be under `.claude/plugins/cache/cqf-skills/`. If it says "Unknown skill", the
   plugins were installed after this session started: stop and ask the user to type
   `/reload-plugins` (or restart Claude Code), then run `/assess` again. Never fall back
   to the bare skill name.
3. For each measure `<n>`:
   - `reports/work/<n>-extract.json` must exist. If not, tell the user to run
     `/extract <n>` and skip this measure.
   - `uv run python scripts/check_extract.py reports/work/<n>-extract.json` must report
     0 errors. Otherwise skip the measure and show the errors.
   - If `reports/work/<n>-terminology.json` is missing, run
     `uv run python scripts/terminology.py <n>` (it uses VSAC if `VSAC_API_KEY` is set;
     never print the key).
   - Save `uv run python scripts/measure_info.py <n>` output to
     `reports/work/<n>-measure-info.json`. If the measure isn't in the list, note it and
     continue.
4. Get the pinned cqf-skills commit from `.claude/settings.json`
   (`extraKnownMarketplaces.cqf-skills.source.ref`).

## 2. Assess: One Sub-Agent per Measure

Run measures in parallel, one sub-agent each (model **sonnet**, effort **high**), with
the brief below, filled in. The sub-agent writes only `reports/<n>.json`. If the measure
already has a folder (`reports/<n>-*/`), move the old report aside first or tell the user,
so the measure doesn't end up with two reports.

### Assessment Brief

You are assessing whether MIPS CQM **`<n>`** can be expressed as a FHIR-based eCQM:
CQL against **US Quality Core 0.5.0**, authored in **MADiE 4.2.3**. Your job is to
produce **findings with evidence**. You never assign a score: `scripts/score.py`
calculates it from your findings (ADR-0004).

**Inputs** (all repo-relative):

- `reports/work/<n>-extract.json`: what the spec says, with page numbers. It's your
  primary source.
- `reports/work/<n>-terminology.json`: VSAC evidence for every code and data element.
- `reports/work/<n>-measure-info.json`: the measure-list row (2027 changes, eCQM ID,
  collection types).
- The spec text: `inputs/specs-md/<md>`. Read a page only to confirm something the
  extract doesn't settle.
- The rubric: `rubric/criteria.md` and `rubric/severity-and-scoring.md` (severity
  definitions, and one finding per distinct issue), `rubric/report-format.md` (evidence
  rule) and `rubric/report.schema.json` (exact output format).

**Domain knowledge.** Use these plugin skills through the Skill tool, always with the
full namespaced name. Never use the bare names: same-named personal skills may exist
and must not be used.

- `fhir:usqualitycore` for C2: profiles, elements, negation profiles, the QDM mapping.
- `cql:cms-qmd` for C3: the CMS QMD patterns, existing logic in CQMCommon,
  CQMElements and the like, and known issues.
- `cql:madie` for C4: what MADiE accepts and rewrites, scoring and population
  handling.
- `cql:cql` for CQL semantics questions.

If a skill says to run `python3`, run `uv run python` instead.

**Work through every criterion** (C1–C5) and every submission criteria and population
in the extract.

- **C1 Terminology:**
  - **Quality-data codes:** use the terminology file. For each quality-data code,
    record what clinical data an eCQM would need instead. Group related codes (for
    example all performance-met/not-met codes for one submission criteria) into **one
    finding**. Grade the replacement **minor** if active published value sets (VSAC,
    eCQM release, or a published eCQM's value sets) already cover the clinical data, or
    if it needs a new value set whose codes the spec determines. Grade it **moderate**
    if a design decision about which data counts is needed: the spec gives only
    examples, leaves a parameter open, or names a concept that published value sets
    define differently. A retired value set covers nothing, though it can seed a new
    one. Check each value set's status with
    `uv run python scripts/vsac.py valueset <oid>`.
  - **Value set coverage:** report which data elements already have an
    eCQM-release value set covering ≥ 80% of their codes (reuse), and which would need
    new value sets.
  - **System-agnostic matches:** a value-set match for a code isn't proof of the same
    code system (see the caveats in the terminology file).
- **C2 Data model:** map every extract data element to a US Quality Core 0.5.0
  profile and element, and record it in `dataElements`. A direct mapping, including to
  the general-purpose profile the QDM mapping names (such as Observation Clinical Result
  or Simple Observation), is **not a finding**: give it status `mapped` and no
  `findingIds`. Record a C2 finding only to flag:
  - missing profiles
  - extensions needed
  - negation rationale (medical/system reason exceptions map to US Quality Core
    negation profiles: check which ones exist)
  - a choice between profiles that changes which data counts
  - instrument or assessment results that need LOINC-coded observations
- **C3 CQL expressibility:** timing relationships, episode vs patient basis,
  multiple submission criteria, minimum thresholds, risk adjustment, patient-reported
  instruments, and anything that needs clinician judgement. Cite similar existing eCQM
  or dQM logic where it exists (`cql:cms-qmd`). Flag where none exists.
- **C4 MADiE/tooling:** the scoring type and basis, multiple submission criteria
  (separate measures, or groups/strata?), stratification, and whether MADiE 4.2.3
  supports each. Mark each claim `verified` (backed by `cql:madie` content) or
  `inferred`.
- **C5 Other:** licensed instruments, registry-only or attestation data, 2027
  substantive changes (if `substantiveChanges2027` is true, add a finding that the
  2026 spec may not reflect the 2027 measure), inverse measures, anything else.

**One criterion owns each issue.** Never charge the same issue under two criteria. If
an issue touches several, record it once under its owner and mention it in the others'
text without a finding:

- C1 owns codes and value sets: which codes or value sets exist, need authoring, or
  replace a quality-data code.
- C2 owns where data lives: the profile, element, extension or negation profile.
- C3 owns logic: timing, judgement, thresholds, episode handling, how the CQL is written.
- C4 owns MADiE: what it accepts, population and group structure, test cases.
- C5 owns the non-technical concerns: licensing, attestation, 2027 changes,
  registry-only data, workflow. Never put a technical issue in C5: C5 doesn't count in
  the score. Grade a C5 finding **severe** only if it stops the conversion going ahead
  (for example a licence that forbids eCQM use, or data that no EHR holds). That marks
  the measure as blocked.

For example, "no structured data for 'symptomatic'" is a C2 finding (no element captures
it) or a C3 finding (it needs clinician judgement), not both: pick the root cause.

A design decision is one issue too, recorded once under its owner: which codes count
belongs to the C1 finding that replaces the quality-data code, which profile or source
holds the data to C2, and timing, thresholds and how values are compared to C3.

**Severity:** apply the definitions and the **Grading Rules** in
`rubric/severity-and-scoring.md` exactly. Ask yourself: is it mechanical (trivial),
routine (minor), a design decision with a known pattern (moderate), new territory or new
EHR data capture (major), or does it block faithful conversion (severe)? Use **severe**
only for true blockers.

**Before grading any C1–C4 finding major**, run the three checks in the Grading Rules
and record each search as evidence:

1. US Quality Core 0.5.0: a profile and element that can hold the data, including
   Simple Observation, Observation Clinical Result with `partOf` a Procedure, Procedure
   `performed[x]` and Condition onset.
2. `cql:cms-qmd` pattern pages: `pattern_observations`, `pattern_conditions`,
   `pattern_procedures`, `pattern_encounters` and any others that fit.
3. If the measure has a CMS eCQM ID (see the measure-info file), its published logic. Try
   fetching the CQL (for example from the cqframework or eCQI GitHub repositories) and
   cite what it does. If you can't open it, say so and mark the finding `inferred`.

A finding is major only in one of two cases: **no home** (all three checks find nothing
and the data needs new EHR capture), or **changed meaning** (the data has a home, but the
only faithful CQL counts a materially different set of patients or events than the spec;
say what each counts and why the difference is material). Otherwise grade **moderate**
at most. Data that exists but is often held outside the EHR is a C5 flag, not a C1–C4
major. "No code exists" alone is moderate.

**Faithful means faithful to the model, not populated in practice** (ADR-0015). If a
profile and element can hold what the spec describes, changed meaning fails whatever the
capture rate; it holds only when every representation the model offers miscounts. The two
routes don't compose: data with a home but no capture is moderate at most, with the gap
recorded as a major C5 flag that the C1–C4 finding names. A choice between two homes that
count different sets, at least one of them faithful, is a design decision: moderate.

**Evidence:** every finding cites at least one item:

- `spec` with `page`
- `code`
- `value-set` (OID)
- `profile` (canonical URL or name)
- `ecqm` (CMS id)
- `madie` (what the madie skill says)

Findings without evidence are not allowed.

- **Cite only what you checked in this run.** An `ecqm` citation (a CMS id) or a named
  pattern must have been opened in this run, through `cql:cms-qmd` or another skill, and
  must actually contain what you say it does. Don't cite an eCQM from memory. If you
  believe a similar eCQM exists but couldn't open it, say so and mark the finding
  `inferred`.
- **A search that found nothing is evidence.** When a finding says something doesn't
  exist (no profile, no value set, no pattern), record where you looked: the skill and
  file, or the VSAC query, and that it returned nothing.

**Confidence:**

- `verified`: checked against VSAC data, the US Quality Core definitions, MADiE
  content or a published eCQM. Use it only if you **opened that content in this run**
  (a skill file you read, a terminology-file entry). Knowing it is not enough.
- `inferred`: domain reasoning only
- `unverified`: couldn't be checked; list it in `itemsToVerify`

**Output:** `reports/<n>.json`, valid against `rubric/report.schema.json`.

- `status`: `assessed`.
- `measure.shortName`: a 2–4 word name for the report folder, for example "COPD
  Spirometry" or "OSA Therapy Adherence".
- `environment`: `usQualityCore` `0.5.0`, `madie` `4.2.3`, `vsacAvailable` (from the
  terminology file), `aiModel` (your model id), `runDate` (today, YYYY-MM-DD),
  `cqfSkills` `<pinned commit>`.
- `source`: specFile, specYear (from the extract), targetProgramYear `2027`,
  `substantiveChangesInTargetYear` from measure info, and `notes` if relevant.
- `summary`: 3–5 plain-language sentences for a non-technical reader (CMS/AIR).
- Finding ids are `<n>-C<k>-NN`, for example `052-C3-01`: the measure number, the
  criterion and a two-digit index counted within that criterion. Use the full id
  wherever you refer to a finding, including in other findings' text.
  `dataElements[].findingIds` must refer to real findings.
- **Do not include `scores`.**

Validate before finishing. This must print `[]`:

```sh
uv run python -c "import sys; sys.path.insert(0,'scripts'); from feasibility.report import check_report, load_json; from feasibility import SCHEMA_PATH; print(check_report(load_json('reports/<n>.json'), load_json(SCHEMA_PATH), '<n>'))"
```

Report back briefly: the number of findings by criterion and severity, the main
blockers, items to verify, and anything you were unsure about.

## 3. Review: One Sub-Agent per Measure

After each assessment, run a separate reviewer sub-agent (model **sonnet**, effort
**medium**) that **did not write the report**. It reads the report (`reports/<n>.json`, or
`reports/<n>-*/<n>.json` if it has been scored before), the same
inputs and the rubric, and checks:

- every finding's evidence (page numbers, codes, OIDs) against the extract, the
  terminology file and the spec text
- that severities follow the rubric definitions consistently
- that no issue is split into several findings, charged under two criteria (see "One
  criterion owns each issue" in the brief), or missing (every quality-data code group,
  every data element, every criterion)
- that no direct mapping is recorded as a finding, and that each design decision is
  charged once, under its owner (ADR-0014)
- that every `ecqm` or pattern citation is real and says what the finding claims, and
  that `verified` findings point at content that was actually checked

- that every finding at the measure's highest C1–C4 severity is graded correctly. These
  set the measure's effort class (ADR-0013), so confirm or challenge each one explicitly.
  For a major finding, check that the three Grading Rules checks were run and recorded;
  for a quality-data-code finding, check it is minor unless a design decision about which
  data counts is needed, and that every value set it cites as cover is active in VSAC.
- that no technical issue is filed under C5, and that every major or severe C5 finding
  is graded correctly (severe marks the measure as blocked)
- that a C1–C4 finding held to moderate because the data has a home it rarely occupies
  names the major C5 flag that carries the capture gap (ADR-0015); if there is no such
  flag, the gap has been dropped rather than moved

It reports problems as a list. It does **not** edit any file and does **not** run
`scripts/score.py`. Fix what's confirmed
in the main session (or send it back to the assessor), then re-validate.

## 4. Score and Summarize

1. Run `uv run python scripts/score.py`. It validates every report, calculates scores,
   moves new reports into `reports/<n>-<short-name>/`, writes `<n>.md` there, writes
   `reports/summary.csv` and `reports/summary.md` (with links to each report), and exits
   1 on any invalid report.
2. Show the user one table per run: measure, overall score, band, C1–C5 sub-scores,
   findings by severity, and the top blockers. List the reviewer issues and how each
   was resolved.
