# ADR-0007: Add Checks Beyond the AIR Criteria

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

AIR defined five feasibility criteria: terminology, data model, CQL expressibility,
MADiE/tooling, and other concerns. Several are broad, such as "highlight measures that
might be a challenge to express using CQL". An AI applying them as written would make
different judgments on different runs.

Some issues are also known to be common in MIPS CQMs but are not named in the criteria.
The most important is that many MIPS CQMs rely on **quality-data codes**: HCPCS M-codes,
quality-reporting G-codes (G8000–G9999) and CPT Category II codes. These report a result
("performance met / not met") or stand in for a clinical criterion, rather than
recording a clinical fact. Billing G-codes such as G0438 are ordinary terminology. An
eCQM has to work from the underlying clinical data, so these codes usually can't be
carried over.

## Decision

Keep AIR's five criteria and wording unchanged, and add specific **Additional checks**
under each one in [`rubric/criteria.md`](../../rubric/criteria.md). The two are always
labelled separately, so it is clear which parts are AIR's and which were added.

Main additions:

- **C1:** quality-data codes; codes used directly rather than through a value set
- **C2:** mapping to specific profiles and elements; flags for missing profiles,
  required extensions and negation rationale
- **C3:** a list of logic patterns known to be difficult; citing similar existing eCQMs
- **C4:** scoring type, patient vs episode basis, stratification; whether each claim
  about MADiE was checked or assumed
- **C5:** example concerns such as licensed instruments and attestation-based criteria

## Alternatives Considered

- **Use the criteria exactly as written.** Results would be less consistent and would
  miss quality-data codes, which are expected to be the most common major issue.
- **Replace the criteria with a new framework.** Results would no longer line up with
  AIR's criteria.

## Consequences

- Reports line up with AIR's five criteria, with more specific findings under each.
- When results are compared with other assessments, differences caused by the additional
  checks can be identified.
- Additional checks can be added or removed after the pilot without changing AIR's
  criteria.
