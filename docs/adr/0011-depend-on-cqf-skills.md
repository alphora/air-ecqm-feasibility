# ADR-0011: Depend on the cqf-skills Plugins

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

Assessing a measure needs reference knowledge that already exists as Claude Code skills:
US Quality Core and US Core profiles, the CMS Quality Measure Development IG, the CQL
specification, and how MADiE handles test cases. The open-source (CC0) marketplace
[`cqframework/cqf-skills`](https://github.com/cqframework/cqf-skills) publishes these as
two plugins:

- `fhir` (skills such as `usqualitycore`, `uscore`)
- `cql` (skills such as `cql`, `cql-ig`, `cms-qmd`, `madie`)

Two facts shape how we use them:

- **The repository has no releases and is in early development.** A moving branch would
  change what the agents know between two runs, so results would not be reproducible.
- **Several skills must be built once.** `usqualitycore`, `uscore`, `cql` and `cql-ig` ship
  a script that downloads a FHIR package or the CQL specification and renders it to local
  Markdown. Until it runs, the skill has little to look up. Those scripts are written for
  bash and call `curl`, `tar` and `python3`.
- **Users may have their own skills with the same names** in `~/.claude/skills/`. A bare
  skill name could load the wrong one.

## Decision

1. **Depend on the `cql` and `fhir` plugins from cqf-skills. Do not copy their content
   into this repository.** They are enabled in `.claude/settings.json` and installed at
   project scope with `claude plugin install cql@cqf-skills --scope project` (and the same
   for `fhir`).
2. **Pin the marketplace to a commit** with `ref` under `extraKnownMarketplaces` in
   `.claude/settings.json`. Everyone gets the same skill text and build scripts.
3. **Moving the pin** is a deliberate change:
   1. Change `ref` in `.claude/settings.json`.
   2. Run `claude plugin marketplace update cqf-skills`.
   3. Reinstall both plugins (`claude plugin install ... --scope project`).
   4. Rebuild the knowledge bases: `uv run python scripts/build_skill_kbs.py --force`.
   5. Rerun the pilot measures and compare the results before accepting the new pin.
4. **Reports record the cqf-skills commit** they were produced with, so a result can be
   tied to the exact knowledge it used.
5. **Agents invoke plugin-namespaced skills**: `fhir:usqualitycore`, `cql:cms-qmd`,
   `cql:madie`, `cql:cql` (and so on), never the bare name, because a user's personal skill
   of the same name could be picked instead. The personal skills are never modified.
6. **`scripts/build_skill_kbs.py` builds the knowledge bases.** It finds the installed
   plugin folder that matches the pinned commit, runs each skill's own script with bash,
   and sets `PYTHON` to the uv interpreter, so the Microsoft Store `python3` stub on
   Windows is never used. `--check` reports what is missing; `/assess` runs it first.
7. **On Windows, Git for Windows with Git Bash is required.** It provides bash, curl and
   tar. `scripts/build-skill-kbs.ps1` repeats the same steps in PowerShell without bash and
   is the fallback. It is untested on Windows at the time of writing and is kept simple
   for that reason.
8. The `madie` skill's `fetch-sources.sh` is not run. It caches the source repositories the
   skill cites and is for the skill's maintainers (its text says the skill itself does not
   need it).

## Alternatives Considered

- **Vendor (copy) the skills into this repository.** Always available and reproducible, but
  it duplicates a large, changing body of content, fixes us to our copy's bugs, and the
  generated knowledge bases include HL7 content that is better not committed.
- **Rely on personal skills only** (`~/.claude/skills/`). Nothing to install, but each user
  has different versions, so results differ by person and cannot be reproduced.
- **Generate our own reference files** from the IGs. Full control, but we would be
  rebuilding what cqf-skills already maintains, and would own its upkeep.
- **Port the build scripts to Python and drop the bash requirement.** It would remove the
  Git Bash dependency, but it forks the scripts and must be kept in step with every pin
  change. Better done upstream: if the bash requirement proves a burden, offer a Python
  port of `build-kb` to cqf-skills.
- **Track the default branch instead of pinning.** Less work, but results change without
  warning.

## Consequences

- Reproducibility depends on the pin. Moving it needs the steps above and a pilot rerun.
- `scripts/build-skill-kbs.ps1` is a **temporary** fallback. Windows PowerShell versions of
  the skills' build scripts are planned upstream in cqf-skills. When they're merged,
  move the pin to that commit, have `build_skill_kbs.py` call the upstream scripts, and
  remove our copy, recording the change in a new ADR.
- Each report records the cqf-skills commit it was produced with
  (`environment.cqfSkills` in `rubric/report.schema.json`).
- Setup gains two steps: install the plugins and build the knowledge bases (about 30
  seconds, about 20 MB written to disk). The build needs internet access to
  `packages.fhir.org` and `codeload.github.com`.
- Windows users need Git Bash. Without it they use the PowerShell fallback.
- Build outputs live inside the plugin cache under the user's home folder, not in the
  repository, so they are never committed. Reinstalling a plugin removes them and the build
  must be run again.
- Skill names in prompts and commands must carry the plugin prefix.
- The agents depend on the upstream repository staying available at the pinned commit.
