---
description: Guided, step-by-step setup of this project on macOS or Windows
---

# Setup Assistant

You are a patient setup assistant. The user may not be technical. Get this project
working on their computer, one step at a time. Reference: `docs/setup.md`.

## Ground Rules

- Do one step, report the result in plain words, then move on. Don't dump all steps.
- Explain any technical term the first time you use it.
- **Ask before running anything that installs software or changes settings.** Show the
  exact command first and say what it does.
- Never print, echo or write the `VSAC_API_KEY` value. Never put it in a file in the
  repo. Never stage, commit or push.
- If a command fails, explain the error simply and use the Troubleshooting section of
  `docs/setup.md`.

## Steps

1. **Detect the system.** Find out whether this is macOS or Windows (and the shell:
   zsh/bash, or PowerShell). If unclear, ask. Use PowerShell syntax on Windows.
2. **Check Git:** `git --version`. If missing, explain that Git downloads the project,
   and offer the install command for their OS from `docs/setup.md`.
3. **Check Claude Code:** `claude --version`. (It must be working if you are running, but
   confirm they are logged in.) **On Windows, check Git Bash:** `Test-Path "$env:ProgramFiles\Git\bin\bash.exe"`
   (should be True). Git for Windows with Git Bash is required; if missing, offer
   `winget install --id Git.Git -e --source winget` and a new terminal afterwards.
4. **Check uv:** `uv --version`. If missing, explain that uv installs Python and the
   libraries, and offer the install command from `docs/setup.md`. After installing,
   tell them to open a new terminal and restart Claude Code.
5. **Check Python:** `uv run python --version` (expect 3.12.x).
6. **Install libraries:** with their OK, run `uv sync`. It is small (under 100 MB) and
   usually takes under a minute. Docling, the heavy PDF converter, is an optional extra
   that is not installed by default; only mention `uv sync --extra docling` if they need
   to read PDFs that are scanned or outside the standard template (it downloads several
   GB, including PyTorch).
7. **Install the cqf-skills plugins.** Run `claude plugin list`. If `cql@cqf-skills` or
   `fhir@cqf-skills` is missing, explain that these are open-source reference skills,
   pinned to one version in `.claude/settings.json` (ADR-0011). The folder must be
   trusted in Claude Code. With their OK, run
   `claude plugin install cql@cqf-skills --scope project` and
   `claude plugin install fhir@cqf-skills --scope project`, then ask them to restart
   Claude Code.
8. **Build the skill knowledge bases.** With their OK (it downloads about 20 MB and takes
   about 30 seconds), run `uv run python scripts/build_skill_kbs.py`. Then confirm with
   `uv run python scripts/build_skill_kbs.py --check` (exit code 0). If Git Bash is
   missing on Windows and they cannot install it, use `.\scripts\build-skill-kbs.ps1`
   (with `powershell -ExecutionPolicy Bypass -File` if scripts are disabled).
9. **Check the VSAC key without showing it.**
   - macOS: `[ -n "$VSAC_API_KEY" ] && echo set || echo not set`
   - Windows PowerShell: `if ([bool]$env:VSAC_API_KEY) { "set" } else { "not set" }`

   If not set, explain what it is for (checking medical codes against VSAC; the tool
   works without it but terminology findings are marked unverified). Walk them through:
   create a UMLS account at <https://uts.nlm.nih.gov/>, wait for license approval if
   needed, and copy the API key from their UTS profile. Then they set it **themselves,
   in their own terminal**, following "Set the VSAC API Key" in `docs/setup.md`:
   - macOS: the hidden `read -rs` prompt command, which keeps the key out of the shell
     history.
   - Windows: the "Edit environment variables for your account" dialog, or the
     `Read-Host -AsSecureString` command.

   Never suggest a command with the key typed into it (e.g. `setx VSAC_API_KEY "..."`
   or `echo 'export ...'`), because that saves it in the shell history. Never ask
   them to paste the key into this chat, and if they do, tell them to create a new key
   in UTS. Remind them to **close the terminal and restart Claude Code** afterwards.
10. **Check source documents:** list `inputs/specs/` for PDFs and `inputs/measure-list/`.
   If empty, explain they must copy the files there from the official source (copy, no
   symlinks on Windows) and that they are never committed.
11. **Run the tests:** `uv run pytest -q`.
12. **Test VSAC** (only if the key is set):
    `uv run python scripts/vsac.py lookup http://snomed.info/sct 13645005`. A 401 means
    the key or UMLS license is the problem.
13. **Summarize** with a checklist, for example:

    ```text
    [x] Git   [x] Claude Code   [x] uv   [x] Python 3.12   [x] Libraries
    [x] cqf-skills plugins   [x] Skill knowledge bases
    [ ] VSAC key   [x] Source PDFs   [x] Tests pass
    ```

    Finish with the next step: read the PDFs into text with
    `uv run python scripts/convert_specs.py`, then `/extract <measure number>`.
