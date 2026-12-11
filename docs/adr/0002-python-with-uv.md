# ADR-0002: Use Python, Managed with uv

- **Status:** Accepted. The dependency list was updated by
  [ADR-0010](0010-read-specs-with-pypdf-and-template-parser.md) (pypdf replaced Docling).
- **Date:** 2026-12-10

## Context

Some parts of the tool must work the same way every time and must not depend on the AI:
converting and extracting specs, checking report structure, calculating scores, calling
the VSAC API, and writing the roll-up file. These parts need code.

The tool is used by technical teams that build and convert measures, not by end users.
The priority is the most accurate and reliable result, not the smallest install.
Measure conversion work at this scale is carried out by technical teams, so one setup
command is a reasonable cost.

## Decision

Write all scripts in **Python 3.12 or later**. Manage the project with
[uv](https://docs.astral.sh/uv/):

- `pyproject.toml` lists the dependencies. `uv.lock` pins exact versions so every
  machine gets the same packages.
- `.python-version` pins the Python version. uv installs it if it's missing.
- Setup is one command: `uv sync`. Scripts run with `uv run python scripts/<name>.py`.
- Use a well-maintained library where one exists, rather than writing our own. Current
  dependencies:
  - `jsonschema` for report validation
    ([ADR-0003](0003-report-validation-with-jsonschema.md))
  - `pypdf` for reading specification PDFs and `pypdfium2` for rendering a page to an
    image ([ADR-0010](0010-read-specs-with-pypdf-and-template-parser.md))
  - `docling` as an optional extra (`uv sync --extra docling`), for scanned or
    non-template PDFs only
  - `pytest` (development only) for running tests

### Why Python

- **The best libraries for this work are in Python.** That includes document conversion
  (pypdf, and Docling for harder documents), JSON Schema validation and HTTP clients.
- **Readable.** The scoring rules must be checkable by the people relying on the scores.
  Measure developers and informaticists are more likely to know Python than any other
  language.
- **No build step.** Scripts run directly.
- **Works well with Claude Code.** Claude Code can run, test and explain Python scripts
  directly.

### Why uv

- One command creates the environment, installs the right Python, and installs pinned
  dependencies.
- The lock file makes runs reproducible across machines and over time.
- Much faster than `pip` with `venv`, which matters for large optional dependencies such
  as Docling's.

## Alternatives Considered

- **Python standard library only, no installs.** This was the first approach, chosen
  when the tool was expected to be run by non-technical users. It would remove the setup
  step, but it would mean a hand-written schema validator and no good way to convert
  PDFs. Accuracy matters more than zero setup, so it was dropped. It stays a fallback if
  a no-install version is ever needed: the scoring and rendering code still uses only
  the standard library.
- **pip with `requirements.txt`.** It doesn't manage the Python version, and pinning is
  weaker without a lock file.
- **TypeScript / Node.js.** Its document-conversion libraries are weaker, and it would
  add a separate runtime.
- **Java.** Common in FHIR tooling, but much wordier for small scripts, and it has no
  equivalent of Docling.

## Consequences

- Users need uv and Claude Code. uv installs Python itself.
- The first `uv sync` is small (about 56 MB). Installing the optional Docling extra
  downloads large packages, because Docling depends on PyTorch.
- Dependency upgrades go through `uv lock --upgrade`, and the tests must pass before the
  new lock file is committed.
