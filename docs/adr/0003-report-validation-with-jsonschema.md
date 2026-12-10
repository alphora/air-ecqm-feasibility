# ADR-0003: Validate Reports with `jsonschema`

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

The AI writes each measure's findings as JSON, in the structure defined by
[`rubric/report.schema.json`](../../rubric/report.schema.json). Before calculating a
score, the scoring script must confirm that a report follows that structure. For
example:

- every finding has a severity
- the severity is one of the five allowed values
- every finding cites at least one piece of evidence

An invalid report must be rejected, not scored. A missing or misspelled severity would
otherwise silently produce a wrong score.

## Decision

Validate reports with the [`jsonschema`](https://python-jsonschema.readthedocs.io/)
package, using JSON Schema draft 2020-12 with format checking turned on (so
`format: date` is enforced).

- `report.schema.json` is the single definition of the report format.
- The scoring script checks the schema itself at startup, then validates each report.
- Errors are reported with the JSON path of the problem (e.g.
  `$.findings[0].severity`), sorted by path, so the output is the same on every run.
- **`pattern` follows the JSON Schema standard.** JSON Schema patterns use ECMA-262
  (JavaScript) rules, where `$` matches only at the very end of the text. `jsonschema`
  uses Python regular expressions, where `$` also matches before a trailing newline, so
  `"052\n"` would pass `^[0-9]{3}$`. The validator overrides the `pattern` keyword to
  treat `$` as end-of-text. The schema keeps standard patterns, so other JSON Schema
  tools read it correctly.
- Rules that span several fields are checked in code after schema validation, because
  JSON Schema can't express them. Examples: the file name matches the measure number,
  finding IDs are unique, and data elements refer only to findings that exist.

## Alternatives Considered

- **A hand-written validator for the parts of JSON Schema we use.** This was built
  first, when the tool had to run with no installs (see
  [ADR-0002](0002-python-with-uv.md)). It worked, but it covered only the keywords our
  schema used, and every new keyword meant more code to write and test. A maintained
  library supports the whole standard. Dropped once installs were allowed.
- **Write end-of-text anchors into the schema** (`\Z`). This fixes the `$` problem for
  Python only. `\Z` isn't valid in ECMA-262, so other JSON Schema tools would misread
  the schema.
- **Skip validation and trust the AI's output.** Malformed output would produce wrong
  scores without anyone noticing.

## Consequences

- The schema can use any JSON Schema 2020-12 feature.
- The tests check *our* schema: that it is valid, and that it accepts a good report and
  rejects each kind of bad one. They don't re-test the library, except for the
  `pattern` override, which has tests for trailing newlines.
- The `pattern` override needs re-checking whenever `jsonschema` is upgraded, in case
  the library changes how it handles patterns.
