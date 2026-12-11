# eCQM Feasibility Assessment Tool

This tool helps assess whether a MIPS clinical quality measure (CQM) can be converted
to a FHIR-based eCQM written in CQL against **US Quality Core 0.5.0** and authored in
**MADiE 4.2.3**.

For each measure, the specification is read, checked against five criteria, and given a
feasibility score from 0 to 100. The score is **calculated by a script from the
findings**; the AI never picks it.

| Criterion | Question |
| --- | --- |
| C1 Terminology | Can the codes and code systems be expressed in VSAC? |
| C2 Data model | Can the data be represented in US Quality Core 0.5.0? |
| C3 CQL | Can the logic be expressed in CQL? |
| C4 MADiE | Does the measure work with MADiE 4.2.3 tooling? |
| C5 Other | Any other concerns? |

New here or stuck? Open Claude Code in this folder and type `/setup`.

## Repository Map

| Path | What it holds |
| --- | --- |
| `rubric/` | Criteria, severity levels, scoring values, JSON schemas |
| `docs/` | Setup guide and architecture decision records (`docs/adr/`) |
| `scripts/` | `convert_specs.py`, `parse_spec.py`, `render_page.py`, `vsac.py`, `score.py`, `build_skill_kbs.py` and supporting code |
| `.claude/commands/` | Claude Code commands: `/setup`, `/extract`, `/assess` |
| `inputs/` | Source documents: spec PDFs (`specs/`), the measure list (`measure-list/`), Priority MVP measures (`priority-mvp/`) |
| `reports/` | One folder per measure (`<number>-<short-name>/`), `summary.csv` and the roll-up report `summary.md`; working files in `reports/work/` |
| `tests/` | Automated tests |

## Quick Start

Full step-by-step instructions for macOS and Windows are in [docs/setup.md](docs/setup.md).
Once Git, Claude Code and uv are installed:

```sh
git clone https://github.com/alphora/air-ecqm-feasibility.git
cd air-ecqm-feasibility
uv sync
uv run pytest -q
claude plugin install cql@cqf-skills --scope project
claude plugin install fhir@cqf-skills --scope project
uv run python scripts/build_skill_kbs.py
```

The last three lines install the pinned cqf-skills plugins and build their knowledge bases
(about 30 seconds; on Windows this needs Git for Windows with Git Bash, or use
`.\scripts\build-skill-kbs.ps1`). See
[ADR-0011](docs/adr/0011-depend-on-cqf-skills.md).

The specification PDFs (`inputs/specs/`) and the measure list (`inputs/measure-list/`)
come with the repository. Run:

```sh
uv run python scripts/convert_specs.py
```

This reads each PDF into a plain-text file with page markers in `inputs/specs-md/` (the
`.md` name is kept; the content is plain text), using pypdf. It takes about a second per
spec. Docling is an optional alternative for scanned or non-standard PDFs
(`uv sync --extra docling`, then `--engine docling`); see
[ADR-0010](docs/adr/0010-read-specs-with-pypdf-and-template-parser.md).

In Claude Code, type `/extract 052` (use your measure number), then `/assess 052`. The
assessment writes the report into its own folder, for example
`reports/052-copd-spirometry/`, and scores it. For a multi-measure run with sub-agents, start from
[`docs/starter-prompt.md`](docs/starter-prompt.md). `reports/summary.md` links to every
report. To re-score every report, for example after a rubric change, run:

```sh
uv run python scripts/score.py
```

## Learn More

- [Setup guide](docs/setup.md) for macOS and Windows
- [Feasibility criteria](rubric/criteria.md)
- [Severity and scoring](rubric/severity-and-scoring.md)
- [Report format](rubric/report-format.md)
- [Architecture decisions](docs/adr/README.md)
