---
description: Assess CQM-to-eCQM feasibility for measure(s) and write scored reports
argument-hint: <measure number(s), e.g. 052 277 | all>
---

# Assess Measure Feasibility

Assess each measure in `$ARGUMENTS` (`all` means every `reports/work/*-extract.json`) and
produce `reports/<n>.json` and `reports/<n>.md`.

Read first: `rubric/criteria.md`, `rubric/severity-and-scoring.md`,
`rubric/report-format.md`, `rubric/report.schema.json`, and ADRs 0004, 0007, 0008
and 0011.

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
the brief below, filled in. The sub-agent writes only `reports/<n>.json`.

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
    finding**.
  - **Value set coverage:** report which data elements already have an
    eCQM-release value set covering ≥ 80% of their codes (reuse), and which would need
    new value sets.
  - **System-agnostic matches:** a value-set match for a code isn't proof of the same
    code system (see the caveats in the terminology file).
- **C2 Data model:** map every extract data element to a US Quality Core 0.5.0
  profile and element, and record it in `dataElements`. Flag:
  - missing profiles
  - extensions needed
  - negation rationale (medical/system reason exceptions map to US Quality Core
    negation profiles: check which ones exist)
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

**Severity:** apply the definitions in `rubric/severity-and-scoring.md` exactly. Ask
yourself: is it mechanical (trivial), routine (minor), a design decision with a known
pattern (moderate), new territory or new EHR data capture (major), or does it block
faithful conversion (severe)? Use **severe** only for true blockers.

**Evidence:** every finding cites at least one item:

- `spec` with `page`
- `code`
- `value-set` (OID)
- `profile` (canonical URL or name)
- `ecqm` (CMS id)
- `madie` (what the madie skill says)

Findings without evidence are not allowed.

**Confidence:**

- `verified`: checked against VSAC data, the US Quality Core definitions, MADiE
  content or a published eCQM
- `inferred`: domain reasoning only
- `unverified`: couldn't be checked; list it in `itemsToVerify`

**Output:** `reports/<n>.json`, valid against `rubric/report.schema.json`.

- `status`: `assessed`.
- `environment`: `usQualityCore` `0.5.0`, `madie` `4.2.3`, `vsacAvailable` (from the
  terminology file), `aiModel` (your model id), `runDate` (today, YYYY-MM-DD),
  `cqfSkills` `<pinned commit>`.
- `source`: specFile, specYear (from the extract), targetProgramYear `2027`,
  `substantiveChangesInTargetYear` from measure info, and `notes` if relevant.
- `summary`: 3–5 plain-language sentences for a non-technical reader (CMS/AIR).
- Finding ids are `C<k>-NN`, and `dataElements[].findingIds` must refer to real
  findings.
- **Do not include `scores`.**

Validate before finishing. This must print `[]`:

```sh
uv run python -c "import sys; sys.path.insert(0,'scripts'); from feasibility.report import check_report, load_json; from feasibility import SCHEMA_PATH; print(check_report(load_json('reports/<n>.json'), load_json(SCHEMA_PATH), '<n>'))"
```

Report back briefly: the number of findings by criterion and severity, the main
blockers, items to verify, and anything you were unsure about.

## 3. Review: One Sub-Agent per Measure

After each assessment, run a separate reviewer sub-agent (model **sonnet**, effort
**medium**) that **did not write the report**. It reads `reports/<n>.json`, the same
inputs and the rubric, and checks:

- every finding's evidence (page numbers, codes, OIDs) against the extract, the
  terminology file and the spec text
- that severities follow the rubric definitions consistently
- that no issue is split into several findings, and that none is missing (every
  quality-data code group, every data element, every criterion)

It reports problems as a list. It does **not** edit the report. Fix what's confirmed
in the main session (or send it back to the assessor), then re-validate.

## 4. Score and Summarize

1. Run `uv run python scripts/score.py`. It validates every `reports/*.json`,
   calculates scores, writes `reports/<n>.md` and `reports/summary.csv`, and exits 1
   on any invalid report.
2. Show the user one table per run: measure, overall score, band, C1–C5 sub-scores,
   findings by severity, and the top blockers. List the reviewer issues and how each
   was resolved.
