# CLAUDE.md

Guidance for Claude Code when working in this repository.

## Purpose

This tool assesses whether MIPS CQMs can be converted to FHIR eCQMs (CQL against US
Quality Core 0.5.0, authored in MADiE 4.2.3). Each measure is checked against five
criteria (C1 to C5) and gets a 0 to 100 score calculated from its findings. See
`README.md` and `rubric/criteria.md`.

## Layout

- `rubric/`: criteria, severity and scoring (`scoring.json`), JSON schemas
- `docs/adr/`: architecture decisions; `docs/setup.md`: user setup guide
- `scripts/`: `convert_specs.py` (PDF to text with page markers, pypdf), `parse_spec.py`
  (template parser), `render_page.py` (PDF page to PNG), `vsac.py`, `terminology.py`
  (C1 evidence from VSAC per extract), `measure_info.py` (measure-list row), `score.py`,
  `check_extract.py`, and the `feasibility/` package
- `.claude/commands/`: `/setup`, `/extract`
- `inputs/`: user-supplied source documents (git-ignored)
- `reports/`: generated output; `reports/work/` holds extracts
- `tests/`: pytest tests

## Running Things

Always use `uv run`, never bare `python` or `pip`:

```sh
uv sync
uv run pytest -q
uv run python scripts/score.py
```

Tests must pass with both runners: `uv run pytest -q` and
`uv run python -m unittest discover tests`.

Spec PDFs are read with pypdf, not Docling (ADR-0010). Docling is an optional extra
(`uv sync --extra docling`) for scanned or non-template PDFs only. Do not add AGPL tools
(PyMuPDF, pymupdf4llm, mutool). Claude Code's Read tool cannot render PDFs here: use
`scripts/render_page.py` and Read the PNG.

## Rules

- **Never print, log, echo or write the `VSAC_API_KEY` value.** Check only whether it
  is set. Never put it in a file in the repo.
- **Never commit or add anything from `inputs/`**, nor any source PDF or XLSX
  (ADR-0005). By default do not stage, commit or push at all; show diffs and let the
  user do it.
- **Scores are calculated by `score.py` from findings. The AI never writes a score**
  (ADR-0004).
- Changes to the rubric or scoring need a **new ADR** (copy `docs/adr/template.md`).
  Follow the existing ADRs.
- Delegate per-measure work to sub-agents to save tokens: haiku for extraction, sonnet
  for assessment.
- Markdown must pass `markdownlint-cli2` with `.markdownlint-cli2.jsonc` (100-character
  lines, language on every code fence).
- Handle paths with `pathlib` so code works on macOS, Windows (both slash styles) and
  Linux. Add tests for path changes.
- After a code change, check that tests cover it; add tests if not.
- The `/assess` command is planned, not built yet.

## Helping a Stuck User

If the user has trouble installing or configuring anything, follow
`.claude/commands/setup.md` (the `/setup` command) and the longer `docs/setup.md`.
