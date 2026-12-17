# ADR-0016: Extract Code Ids Allow More Than Three Digits

- **Status:** Accepted. Widens one `pattern` in `rubric/extract.schema.json`. No criterion,
  severity, point value or score formula changes.
- **Date:** 2026-12-17

## Context

`rubric/extract.schema.json` gives each entry in `codes[]` an id matching `^K[0-9]{3}$`,
so an extract can hold at most 999 codes. Measure 144 (Oncology: Medical and Radiation -
Plan of Care for Pain) exceeds that. Its two submission criteria share one ICD-10-CM
cancer-diagnosis list of 1,297 distinct codes; with the encounter, procedure, radiation
and quality-data codes the extract needs 1,341 entries. Extraction produced all of them
and then failed validation with 342 id-pattern errors, one for each id from `K1000` up.

The list is not a contiguous range, so the schema's `isRange` grouping does not apply: the
spec prints the codes individually and an extract that collapsed them would lose the
transcription fidelity `/extract` exists to provide. Nothing else in the repository reads
the three-digit shape: `check_extract.py` treats ids as opaque strings and matches them
only for uniqueness and cross-references, and no script or test parses the digits.

## Decision

Change the `codes[].id` pattern in `rubric/extract.schema.json` from `^K[0-9]{3}$` to
`^K[0-9]{3,}$`. Ids keep at least three digits, so existing extracts stay valid and ids
below 1,000 still read `K001`, `K052`, `K999`. Above 999 they simply grow: `K1000`,
`K1341`.

## Alternatives Considered

- **Leave the pattern and drop codes from large lists.** Rejected: the extract is the
  assessment's primary source, and a partial code list would understate measure 144's
  terminology work under C1 and mislead every later criterion.
- **Represent long lists as ranges.** Rejected: the cancer list is not contiguous, so
  `isRange` would assert membership for codes the spec does not name.
- **Pad to a fixed four or five digits (`^K[0-9]{4}$`).** Rejected: it would invalidate
  every extract already written and buys nothing over an open-ended minimum.

## Consequences

- Extracts of arbitrarily large specs validate. Measure 144 passes `check_extract.py`.
- Code ids are no longer fixed-width, so they do not sort lexically into numeric order
  past `K999`. Nothing in the repository sorts them; anything added later that does must
  sort numerically on the digits.
- The schema no longer caps extract size, so a runaway extraction fails on content checks
  rather than on the id pattern.
