# ADR-0006: Check Terminology Against VSAC, with a Fallback When No Key Is Set

- **Status:** Accepted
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
