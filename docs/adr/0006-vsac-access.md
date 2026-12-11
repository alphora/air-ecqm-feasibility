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
- For VSAC calls the API key is sent only in the request's authorization header. It is
  never logged, cached or included in an error message (search differs: see below).
- **Search by name** (`vsac.py search TEXT --system LOINC`) uses the **UMLS UTS search
  API** (`https://uts-ws.nlm.nih.gov/rest/search/current`) with the same API key. VSAC's
  FHIR API cannot do this: it has no implicit whole-code-system value sets, so
  `ValueSet/$expand?url=http://loinc.org/vs&filter=...` returns 404. Friendly system
  names map to UTS source names (LOINC to `LNC`, SNOMED to `SNOMEDCT_US`, plus ICD10CM,
  ICD10PCS, ICD9CM, CPT, HCPCS and RXNORM). UTS matches records that contain every word
  of the text, so a long phrase can return nothing, and it also returns
  Metathesaurus-only records (`MTHU...`), which are dropped. The first `--confirm` hits
  (default 10, 0 to skip) are looked up in VSAC for its display name and active status.
- **Key handling for search.** UTS accepts the key only as an `apiKey=` query parameter.
  The cache key is the request URL with `apiKey` removed, so the key never appears in a
  cache file name or its content. Responses are scrubbed for the key (plain and
  URL-encoded) before they are cached or returned, and error messages never include the
  URL, so the key is not in a message or an exception's text either. Tests check each of
  these. Results are cached like the other calls, and `--no-cache` bypasses the cache.
