# ADR-0006: Check Terminology Against VSAC, with a Fallback When No Key Is Set

- **Status:** Accepted. Updated 2026-12-10: reverse lookup uses VSAC's live API (see
  Update).
- **Date:** 2026-12-10

## Context

Criterion C1 asks whether a measure's codes are in existing VSAC value sets and whether
its code systems are available in VSAC. An AI cannot answer this reliably from memory,
so it must be checked against VSAC itself.

VSAC access requires a free UMLS (UTS) account and API key. The UMLS license is
personal, so each user needs their own key.

## Decision

- Scripts call the **VSAC FHIR API** (`https://cts.nlm.nih.gov/fhir/`) using the key in
  the `VSAC_API_KEY` environment variable.
- The key is **never written to a file in the repository**. `.gitignore` excludes `.env`
  files.
- Findings checked against VSAC are marked `verified`.
- **Without a key, the run still completes.** Terminology findings are marked
  `unverified` and listed under **Items to verify** in the report.
- To answer "which value sets contain this code?", a local index from code to value
  sets is built from VSAC value set expansions. Whether that index can be committed
  depends on NLM license terms. Until that is confirmed, it is generated locally and
  not committed.

## Alternatives Considered

- **Require a key.** This would block anyone without UMLS access from running the tool at
  all.
- **Rely on the AI's knowledge of VSAC.** Not reliable enough to mark findings as
  verified.

## Consequences

- Users with a key get verified terminology findings. Users without one still get a
  complete report, with the gaps clearly marked.
- Runs depend on VSAC being reachable. A failed call is treated as "unverified", not as
  "code not found".

## Update (2026-12-10): Live Reverse Lookup

The local code-to-value-set index described in the Decision was not built. VSAC's FHIR
API answers the question directly, so no index is needed:

- **Reverse lookup** uses `GET /ValueSet?code=<code>` on the VSAC FHIR API, optionally
  limited to the newest eCQM release library (`ecqm-update-*`). `scripts/vsac.py` makes
  the calls and `scripts/terminology.py` builds the C1 evidence file for each measure.
- **Responses are cached locally** in `.cache/vsac/`, keyed by request URL, so reruns are
  fast and repeatable. The cache is git-ignored and never committed, so the license
  question about committing VSAC content doesn't arise. Use `--no-cache` to refresh.
- **The lookup matches by code only, not by code system.** A value set is returned if it
  contains the same code string in any code system. A match is therefore not proof that
  the measure's code system is the one in the value set. The terminology file records
  this caveat, and assessors must not treat a match as same-system evidence.
- The API key is sent only in the request's authorization header. It is never logged,
  cached or included in an error message.
