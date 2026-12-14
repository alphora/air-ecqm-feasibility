# Starter Prompt for an Assessment Run

Paste the prompt below into a new Claude Code session started in this repository's
folder. It sets Claude up as the supervisor of an assessment run: it delegates the
per-measure work to sub-agents, keeps its own context small, and stops for your decision
where a person has to decide.

Before the first run, finish [setup](setup.md) (or type `/setup`). Replace the measure
numbers in the first line with the measures you want.

## The Prompt

```text
Assess these MIPS CQMs for FHIR eCQM conversion feasibility: <measure numbers, e.g. 112 236 389>.

You are the supervisor. Do not extract, assess or review measures yourself: delegate each
step to sub-agents and keep only their short reports in your context. Follow CLAUDE.md
and the commands in .claude/commands/.

Models and effort (to keep token use low):
- Extraction (/extract): one sub-agent per measure, model haiku, effort medium.
- Assessment (/assess, section 2): one sub-agent per measure, model sonnet, effort high.
- Review (/assess, section 3): one sub-agent per measure, model sonnet, effort medium.
  It must not edit files or run score.py.
- Fixes: send confirmed review points back to the same assessor (resume it), so it keeps
  its context. Don't start a new assessor for fixes.
Run measures in parallel. Brief each sub-agent with the command section to follow, the
measure's file names, and the rules below; don't paste file contents into briefs.

Steps for each measure:
1. Preflight (/assess section 1): skill knowledge bases built, the fhir:usqualitycore
   plugin skill loads, VSAC_API_KEY is set (check only that it is set; never print it).
2. /extract, then `uv run python scripts/check_extract.py` must report 0 errors.
3. `uv run python scripts/terminology.py <n>` and save `scripts/measure_info.py <n>` to
   reports/work/<n>-measure-info.json. Terminology queries VSAC one code at a time: a
   measure with ~1,000 codes can take 30+ minutes, so run these in the background and
   start assessors as each one finishes.
4. Assess, review, fix, then `uv run python scripts/score.py` and
   `npx --no-install markdownlint-cli2 "**/*.md"` (check the exit code).

Rules the assessors and reviewers must follow (they are in the /assess brief; check
that the reports follow them):
- Severity follows rubric/severity-and-scoring.md, including its Grading Rules. Major
  only for "no home" (US Quality Core, cms-qmd patterns and any published eCQM all
  checked, and new data capture needed) or "changed meaning". Record the checks.
- Replacing quality-data codes is minor when active published value sets cover the data
  or the spec determines a new value set's codes; moderate only when a design decision
  about which data counts is needed. Direct mappings go in dataElements, not findings
  (ADR-0014).
- If the measure has a CMS eCQM ID, fetch and read its published CQL (for example from
  the cqframework GitHub repositories) and cite it. Never claim "no pattern exists"
  from the skills alone.
- One finding per issue, owned by one criterion. C5 is non-technical and never scored.
- Use plugin-namespaced skills only (fhir:usqualitycore, cql:cms-qmd, cql:madie,
  cql:cql). Run `uv run python`, never python3.
- Find codes by name with `uv run python scripts/vsac.py search "<short phrase>"
  --system LOINC|SNOMED`; `vsac.py lookup` needs the code system URI.

Stop and ask me before:
- accepting a review change that moves a measure's class (show both arguments),
- any change to the rubric, scoring or an ADR,
- committing or pushing anything,
- doing anything outside these steps.

When done, show one table: measure, score, class, the findings that set the class,
workload, flags, and which review changes you accepted or rejected and why.
```

## Notes

- **Cost.** In the December 2026 test run a measure took about 70k tokens to extract
  (Haiku), 140k to assess and 60k to review (Sonnet), and 20k for fixes.
- **Trying changes safely.** To test a rubric or prompt change, work on a local branch
  that is never pushed, and write re-assessments to a separate folder (for example
  `reports-retest/`) so reviewed reports aren't overwritten.
  `uv run python scripts/score.py reports-retest` scores that folder.
- **Why a supervisor.** Each assessment reads a lot of material. Running it in a
  sub-agent keeps the main session's context, and its cost, small. The supervisor sees
  only the short reports and makes the decisions.
