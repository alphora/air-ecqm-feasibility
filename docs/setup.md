# Setup Guide

This guide takes you from a blank computer to a working copy of this tool, on **macOS**
or **Windows**. You do not need programming experience. Claude Code can also do much of
this with you: once it is installed, open it in the project folder and type `/setup`.

## What You Need

| Item | Why |
| --- | --- |
| Git (on Windows: Git for Windows **with Git Bash**) | Downloads the project; Git Bash runs the skill build scripts |
| Claude Code | The AI assistant that runs the `/extract` command and helps with setup |
| uv | Installs Python and the project's libraries |
| A Claude account | Claude Code needs a Pro, Max, Ultra, Team, Enterprise or Console account |
| A UMLS account and API key | Lets the tool check codes against VSAC (optional, recommended) |
| Source documents | Included in the repository under `inputs/` (spec PDFs and the measure list) |

Without a UMLS key the tool still runs, but terminology findings are marked
`unverified` (see [ADR-0006](adr/0006-vsac-access.md)).

## Opening a Terminal

- **macOS:** press Command+Space, type `Terminal`, press Enter.
- **Windows:** press the Windows key, type `PowerShell`, press Enter. The prompt should
  start with `PS`. All Windows commands in this guide are for PowerShell.

After installing any tool below, **close the terminal and open a new one** so it is
found.

## 1. Install Git

### macOS (Git)

```sh
git --version
```

If Git is missing, macOS offers to install the Command Line Tools. You can also start it
yourself:

```sh
xcode-select --install
```

Or, if you use Homebrew: `brew install git`.

### Windows (Git)

```powershell
winget install --id Git.Git -e --source winget
```

If `winget` is not available, download the installer from
<https://git-scm.com/download/win>. **Git for Windows, including Git Bash, is required**
(it is installed by default). Claude Code uses it, and the skill knowledge-base build in
step 7 needs the `bash`, `curl` and `tar` that come with it.

Check it worked in a new terminal:

```powershell
git --version
```

## 2. Install Claude Code

Official page: <https://code.claude.com/docs/en/setup>

### macOS (Claude Code)

```sh
curl -fsSL https://claude.ai/install.sh | bash
```

Homebrew users can run `brew install --cask claude-code` instead.

### Windows (Claude Code)

```powershell
irm https://claude.ai/install.ps1 | iex
```

Alternative: `winget install Anthropic.ClaudeCode`. The installer shows no progress while
it downloads; wait for the prompt to return.

### Check and log in (both systems)

Open a new terminal, then:

```sh
claude --version
```

You will log in the first time you run `claude` (it opens your browser). The free
claude.ai plan does not include Claude Code.

## 3. Install uv

uv installs the right Python version for you; you do not need to install Python
separately. Official page: <https://docs.astral.sh/uv/getting-started/installation/>

### macOS (uv)

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Or with Homebrew: `brew install uv`.

### Windows (uv)

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```

Or: `winget install --id=astral-sh.uv -e`.

Open a new terminal and check:

```sh
uv --version
```

## 4. Get the Project

Choose a folder for your projects, then download the repository. It's private, so you
need access to it on GitHub first: ask a repository admin to add your GitHub account.
If `git clone` asks you to sign in, follow its prompts. If it fails with "Repository not
found", your account doesn't have access yet.

### macOS (the Project)

```sh
cd ~/projects
git clone https://github.com/alphora/air-ecqm-feasibility.git
cd air-ecqm-feasibility
```

If `~/projects` does not exist, run `mkdir -p ~/projects` first.

### Windows (the Project)

```powershell
mkdir $HOME\projects -Force
cd $HOME\projects
git clone https://github.com/alphora/air-ecqm-feasibility.git
cd air-ecqm-feasibility
```

Keep the folder path short (for example under your user folder, not deep inside
OneDrive) to avoid Windows path-length problems.

## 5. Install the Project's Libraries

From the project folder:

```sh
uv sync
```

This downloads Python 3.12 (from `.python-version`) and all libraries into a private
`.venv` folder.

The first run is small (under 100 MB) and usually takes under a minute. The PDF reader
(pypdf) and the page renderer (pypdfium2) are light libraries.

**Optional: Docling.** The heavy PDF converter Docling is not installed by default. You
only need it for scanned PDFs or PDFs that do not follow the standard specification
layout. It downloads PyTorch and layout models (several gigabytes, 10 minutes or more on a
slow connection). If you need it:

```sh
uv sync --extra docling
```

then add `--engine docling` when converting (see step 11).

The `uv sync` command is the same on both systems; on Windows run it in PowerShell.

## 6. Install the cqf-skills Plugins

The assessment uses reference skills from the open-source `cqframework/cqf-skills`
marketplace (see [ADR-0011](adr/0011-depend-on-cqf-skills.md)). The project pins the exact
version in `.claude/settings.json`. Start Claude Code once in the project folder
(`claude`) and **trust the folder** when asked, so the project settings apply. Then
install the two plugins at project scope:

```sh
claude plugin install cql@cqf-skills --scope project
claude plugin install fhir@cqf-skills --scope project
```

Check that both are listed and enabled, at the version `a6b309986960`:

```sh
claude plugin list
```

If the install says the plugin isn't found in marketplace `cqf-skills`, the marketplace
hasn't been fetched yet. Add it at the pinned commit (the same value as in
`.claude/settings.json`), then run the two install commands again:

```sh
claude plugin marketplace add "cqframework/cqf-skills#a6b3099869600092f627635b53745a4bf787afb4" --scope project
```

**Then restart Claude Code, or type `/reload-plugins` in a running session.** Plugins
installed while a session is open aren't available to that session or its sub-agents
until then. Skills from these plugins are used with the
plugin name in front, for example `fhir:usqualitycore` and `cql:cms-qmd`, so they are not
confused with any personal skills of the same name in `~/.claude/skills/` (which this
project never changes).

## 7. Build the Skill Knowledge Bases

Four of those skills (`usqualitycore`, `uscore`, `cql`, `cql-ig`) need a one-time build
that downloads US Quality Core, US Core and the CQL specification and turns them into local
Markdown. It needs an internet connection and takes about 30 seconds.

```sh
uv run python scripts/build_skill_kbs.py
```

It skips anything already built; add `--force` to rebuild, or `--check` to only report
what is built. On Windows it uses Git Bash (step 1). If Git Bash is not available, use the
PowerShell version instead, which does the same without bash:

```powershell
.\scripts\build-skill-kbs.ps1
```

If PowerShell says scripts are disabled, run it as
`powershell -ExecutionPolicy Bypass -File .\scripts\build-skill-kbs.ps1` (this applies to
that one run). The PowerShell version has not yet been tested on Windows. Rebuild after
reinstalling a plugin or changing the pinned version.

## 8. Set the VSAC API Key

The VSAC API key lets the tool look up codes and value sets. It is personal to you.

1. Create a UMLS account at <https://uts.nlm.nih.gov/> and accept the license. Approval
   can take time (the NLM pages do not state how long), so do this early.
2. Sign in to UTS and open your profile (My Profile). Your API key is shown there.
3. Save it as an environment variable named `VSAC_API_KEY`, as shown below.

Never paste the key into a file in this project, into a chat, or into a commit. The
tool reads it only from the environment.

### macOS (the VSAC API Key)

Run this, paste your key when asked (it won't be shown), then press Enter:

```sh
read -rs "k?Paste your VSAC API key, then press Enter: " && echo "export VSAC_API_KEY=\"$k\"" >> ~/.zshrc && unset k
```

The key is never typed into the command itself, so it doesn't end up in your shell
history. If your shell is bash, use this instead:

```sh
read -rsp "Paste your VSAC API key, then press Enter: " k && echo "export VSAC_API_KEY=\"$k\"" >> ~/.bash_profile && unset k
```

Then open a **new terminal**. To check it is set without showing it:

```sh
[ -n "$VSAC_API_KEY" ] && echo "VSAC_API_KEY is set" || echo "VSAC_API_KEY is NOT set"
```

### Windows (the VSAC API Key)

The simplest way: open Start, search **"Edit environment variables for your account"**,
choose **New** under User variables, enter the name `VSAC_API_KEY`, paste the key as the
value, and click OK.

Or, in PowerShell, run this and paste your key when asked (it is shown as `*`):

```powershell
$s = Read-Host "Paste your VSAC API key" -AsSecureString
[Environment]::SetEnvironmentVariable("VSAC_API_KEY", [System.Net.NetworkCredential]::new("", $s).Password, "User")
Remove-Variable s
```

Don't use `setx VSAC_API_KEY "<your key>"`: the key would be saved in your PowerShell
history. Either way, open a **new terminal** afterwards. To check without showing it:

```powershell
if ($env:VSAC_API_KEY) { "VSAC_API_KEY is set" } else { "VSAC_API_KEY is NOT set" }
```

Restart Claude Code too, so it sees the new variable.

## 9. Check the Source Documents

The source documents come with the repository, so there is nothing to download:

```text
inputs/
├── specs/          # 2026 spec PDFs, e.g. 2026_Measure_052_MIPSCQM.pdf
├── measure-list/   # the MIPS 2027 measure list (.xlsx and the .csv the scripts read)
└── priority-mvp/   # the Priority MVP measures (.xlsx and .csv)
```

If a newer official release comes out, replace the files in one commit and say which
release it is ([ADR-0005](adr/0005-source-documents-not-in-repo.md), Update). See also
`inputs/README.md`.

## 10. Verify the Install

Run the tests:

```sh
uv run pytest -q
```

If you have set the VSAC key, run a lookup (it should print details for the SNOMED CT
code):

```sh
uv run python scripts/vsac.py lookup http://snomed.info/sct 13645005
```

## 11. Run the Workflow

1. **Convert** the PDFs to text (about a second per spec):

   ```sh
   uv run python scripts/convert_specs.py
   ```

   This writes plain text with page markers to `inputs/specs-md/`. Add file names to
   convert only some, or `--force` to redo existing ones. For a scanned or non-standard
   PDF, `--engine docling` uses Docling (needs `uv sync --extra docling`).
   `/extract` also runs the template parser, `scripts/parse_spec.py`, which you can run
   yourself to see each measure's population labels, codes and flags:

   ```sh
   uv run python scripts/parse_spec.py 052
   ```

2. **Extract.** Start Claude Code in the project folder (`claude`) and type:

   ```text
   /extract 052
   ```

   Use your measure number, several numbers (`/extract 052 277`), or `all`. This writes
   `reports/work/052-extract.json`.

3. **Check** an extract (`/extract` runs this for you too):

   ```sh
   uv run python scripts/check_extract.py reports/work/052-extract.json
   ```

4. **Assess:** the `/assess` command is coming soon.
5. **Score** the reports once they exist:

   ```sh
   uv run python scripts/score.py
   ```

How the scores work: [rubric/severity-and-scoring.md](../rubric/severity-and-scoring.md).

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| `uv` or `claude` not found after install | Close and reopen the terminal. If still missing, sign out and in again, or add the install folder to PATH. |
| PowerShell says scripts are disabled | Use the exact uv command above, which sets the policy for that one run. Or run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. |
| Download or SSL errors at work | A corporate proxy may block downloads. Ask IT for the proxy settings and certificate. |
| VSAC returns 401 or "unauthorized" | The key is wrong, not set in this terminal, or your UMLS license is not approved yet. |
| `uv sync` is very slow | Unusual: the default install is under 100 MB. Check your connection or proxy. With `--extra docling` it is several GB and slow on the first run. |
| Docling is slow or runs out of memory | Docling is optional and runs on CPU. Close other programs, convert one PDF at a time, or use the default pypdf engine. |
| `build_skill_kbs.py` says Git Bash was not found | Install Git for Windows (step 1), open a new terminal, and run it again. Or use `.\scripts\build-skill-kbs.ps1`. |
| `build_skill_kbs.py` says a plugin is not installed or is at a different version | Do step 6, then run `claude plugin marketplace update cqf-skills` and reinstall the plugin. |
| Skill build fails while downloading | Check your connection and proxy (`packages.fhir.org` and `codeload.github.com` must be reachable), then run it again. |
| "Docling is not installed" | Run `uv sync --extra docling`, or use the default engine (no `--engine` option). |
| Windows "path too long" errors | Use a short folder path, or enable long paths (below). |

To enable long paths on Windows, run PowerShell as Administrator:

```powershell
New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" `
  -Name LongPathsEnabled -Value 1 -PropertyType DWORD -Force
```

For proxy or SSL problems with uv see <https://docs.astral.sh/uv/>; for Claude Code see
<https://code.claude.com/docs/en/troubleshoot-install>.

## Optional: Tools for Contributors

Markdown files must pass `markdownlint-cli2` with the repo's `.markdownlint-cli2.jsonc`.
It needs Node.js. Install it, then run from the project root:

```sh
npm install -g markdownlint-cli2
markdownlint-cli2
```

On macOS you can use `brew install markdownlint-cli2` instead.
