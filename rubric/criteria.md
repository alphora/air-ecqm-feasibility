# Feasibility Criteria

These criteria decide whether a MIPS CQM can be expressed as a FHIR-based eCQM written
in CQL against US Quality Core.

The five criteria come from AIR. Under each one, **AIR criterion** is the original
wording. **Additional checks** are extra checks that make the criterion easier to apply
consistently. Each finding belongs to exactly one criterion.

## Target Environment

| Item | Version |
| --- | --- |
| Data model | US Quality Core 0.5.0 (on US Core 6.1.0) |
| Authoring tool | MADiE 4.2.3 |
| Terminology service | VSAC (NLM Value Set Authority Center) |

## C1. Terminology (VSAC)

**AIR criterion:** CQM terminology can be expressed in the VSAC environment.

- Codes are included in existing value sets in VSAC.
- Code systems are available in VSAC.

**Additional checks:**

- **Quality-data codes.** Does the measure depend on codes that exist only for quality
  reporting, rather than clinical facts? These are HCPCS M-codes, quality-reporting
  G-codes (G8000–G9999) and CPT Category II codes. They report a result ("performance
  met / not met") or stand in for a clinical criterion. If so, name the clinical data
  that an eCQM would have to use instead. These codes are a reporting artifact, so they
  usually cannot be carried over as they are. Billing G-codes such as G0438 are ordinary
  terminology, not quality-data codes. Grade the replacement by what it needs: **minor**
  if active published value sets already cover the clinical data or the spec determines
  the codes of a new value set, **moderate** if a design decision about which data counts
  is needed (see Grading Rules in `severity-and-scoring.md`).
- **Direct-reference codes.** Note any code used on its own rather than through a value
  set.

## C2. Data Model (US Quality Core 0.5.0)

**AIR criterion:** US Quality Core mappings and properties are available for the CQM's
data elements.

**Additional checks:**

- Map each data element to a specific US Quality Core 0.5.0 profile and element, in the
  report's data element table. A direct mapping is not a finding (see Direct Mappings Are
  Not Findings in `severity-and-scoring.md`).
- Flag data elements with no suitable profile.
- Flag data elements that need an extension.
- Flag data elements that need a negation-rationale profile (e.g., "not done for medical
  reason").
- Flag data elements where the choice between profiles changes which data counts.
- Flag instrument or assessment results that need LOINC-coded observations.

## C3. CQL Expressibility

**AIR criterion:**

- Highlight measures that might be a challenge to express in CQL.
- Flag measures with no similar logic in existing eCQMs.

**Additional checks:**

- Look in particular for complex timing relationships, episode-of-care logic, change
  over time, patient-reported instruments, clinician judgment or free text, and risk
  adjustment.
- When similar logic exists in a published eCQM or dQM, cite that measure.

## C4. MADiE / Tooling (4.2.3)

**AIR criterion:** MADiE supports the measure's scoring type, FHIR model version, CQL
translator version, and similar.

**Additional checks:**

- Compare the scoring type (proportion, ratio, continuous variable, cohort) with what
  MADiE supports for US Quality Core 0.5.0.
- Check patient-based vs episode-based, stratification, and supplemental data elements.
- State whether each claim about MADiE support was **checked** against MADiE or
  **assumed**.

## C5. Other Concerns

**AIR criterion:** Any other concern with converting the measure to an eCQM.

**Additional checks:**

- Proprietary or licensed instruments (e.g., patient-reported tools with licensing
  terms).
- Data usually captured only in registries, claims or paper workflows rather than the
  EHR.
- Criteria based on attestation.
- Measures whose intent would change in an EHR-based form.

C5 is for **non-technical** concerns. Any technical issue belongs in C1–C4. C5 findings
don't change the score, which measures technical effort only. Major C5 findings are
listed as **flags** next to the score. A severe C5 finding means the conversion can't go
ahead until the issue is resolved: the measure is listed separately as **blocked**
([ADR-0013](../docs/adr/0013-effort-class-and-workload-score.md)).
