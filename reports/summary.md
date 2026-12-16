# Feasibility Summary

## Reading This Report

- **Finding IDs** are `<measure>-<criterion>-<index>`. For example, 052-C3-01 is the first C3
  finding for measure 052. The index counts within one measure and one criterion, so the same index
  in another measure is a different finding.
- **Criteria** (see [the criteria](../rubric/criteria.md)):
  - C1 Terminology (VSAC)
  - C2 Data Model (US Quality Core 0.5.0)
  - C3 CQL Expressibility
  - C4 MADiE / Tooling
  - C5 Other Concerns — non-technical; doesn't change the score
- **Severity** (see [severity and scoring](../rubric/severity-and-scoring.md)):
  - Trivial — mechanical work, no decision needed
  - Minor — small, well-understood work
  - Moderate — a design decision, but a known pattern exists
  - Major — no existing pattern, significant reinterpretation or new EHR data capture
  - Severe — blocks faithful conversion
- **Score:** the most serious C1–C4 finding sets the class. More C1–C4 work places the measure lower
  within its class.

Scores measure how hard each measure is to convert to a FHIR eCQM. The class comes from the most
serious terminology, data model, CQL or MADiE finding (C1–C4), and more work places a measure lower
within its class. Non-technical concerns (C5) don't change the score: serious ones are listed as
flags, and blockers are listed separately below (ADR-0013).

## Measures by Effort Class

| Measure | Title | Score | Class | Set by | Workload | Flags |
| --- | --- | --- | --- | --- | --- | --- |
| [277](277-osa-severity-assessment/277.md) | Sleep Apnea: Severity Assessment at Initial Diagnosis | 73 | Moderate feasibility | [277-C1-03](277-osa-severity-assessment/277.md#277-c1-03), [277-C1-04](277-osa-severity-assessment/277.md#277-c1-04), [277-C2-01](277-osa-severity-assessment/277.md#277-c2-01), [277-C3-01](277-osa-severity-assessment/277.md#277-c3-01), [277-C3-02](277-osa-severity-assessment/277.md#277-c3-02) | 47 | [277-C5-01](277-osa-severity-assessment/277.md#277-c5-01): The numerator depends on an AHI, RDI or REI result. |
| [279](279-osa-therapy-adherence/279.md) | Sleep Apnea: Assessment of Adherence to Obstructive Sleep Apnea (OSA) Therapy | 70 | Moderate feasibility | [279-C1-03](279-osa-therapy-adherence/279.md#279-c1-03), [279-C1-04](279-osa-therapy-adherence/279.md#279-c1-04), [279-C1-05](279-osa-therapy-adherence/279.md#279-c1-05), [279-C2-03](279-osa-therapy-adherence/279.md#279-c2-03), [279-C2-05](279-osa-therapy-adherence/279.md#279-c2-05), [279-C3-02](279-osa-therapy-adherence/279.md#279-c3-02), [279-C3-03](279-osa-therapy-adherence/279.md#279-c3-03) | 72 | [279-C5-01](279-osa-therapy-adherence/279.md#279-c5-01): The objective adherence data the measure prefers (CPAP usage downloads) is held in manufacturer or DME telemonitoring portals, and the prescription is often written or filled through a DME supplier…; [279-C5-02](279-osa-therapy-adherence/279.md#279-c5-02): The measure is copyrighted by the AASM, and its text allows reproduction only 'without modification' and for noncommercial purposes (p. |
| [398](398-optimal-asthma-control/398.md) | Optimal Asthma Control | 70 | Moderate feasibility | [398-C1-03](398-optimal-asthma-control/398.md#398-c1-03), [398-C1-04](398-optimal-asthma-control/398.md#398-c1-04), [398-C1-05](398-optimal-asthma-control/398.md#398-c1-05), [398-C2-02](398-optimal-asthma-control/398.md#398-c2-02), [398-C3-01](398-optimal-asthma-control/398.md#398-c3-01), [398-C3-02](398-optimal-asthma-control/398.md#398-c3-02), [398-C3-03](398-optimal-asthma-control/398.md#398-c3-03), [398-C4-01](398-optimal-asthma-control/398.md#398-c4-01) | 73 | [398-C5-01](398-optimal-asthma-control/398.md#398-c5-01): Three of the four required instruments carry commercial copyright or trademark: ACT (QualityMetric Incorporated), C-ACT (GlaxoSmithKline) and ATAQ (Merck Sharp and Dohme), and the ACQ is distributed…; [398-C5-03](398-optimal-asthma-control/398.md#398-c5-03): Component 2 and part of component 1 rest on patient-reported data that is often held outside the structured EHR. |
| [503](503-pam-gains/503.md) | Gains in Patient Activation Measure (PAM) Scores at 12 Months | 70 | Moderate feasibility | [503-C1-02](503-pam-gains/503.md#503-c1-02), [503-C1-05](503-pam-gains/503.md#503-c1-05), [503-C2-01](503-pam-gains/503.md#503-c2-01), [503-C3-01](503-pam-gains/503.md#503-c3-01), [503-C3-02](503-pam-gains/503.md#503-c3-02), [503-C4-01](503-pam-gains/503.md#503-c4-01) | 75 | [503-C5-01](503-pam-gains/503.md#503-c5-01): The PAM is a proprietary, licensed instrument.; [503-C5-02](503-pam-gains/503.md#503-c5-02): The measure depends on data most EHRs do not hold. |
| [052](052-copd-spirometry/052.md) | Chronic Obstructive Pulmonary Disease (COPD): Spirometry Evaluation and Long-Acting Inhaled Bronchodilator Therapy | 69 | Moderate feasibility | [052-C1-01](052-copd-spirometry/052.md#052-c1-01), [052-C1-02](052-copd-spirometry/052.md#052-c1-02), [052-C1-03](052-copd-spirometry/052.md#052-c1-03), [052-C1-04](052-copd-spirometry/052.md#052-c1-04), [052-C2-01](052-copd-spirometry/052.md#052-c2-01), [052-C3-01](052-copd-spirometry/052.md#052-c3-01), [052-C3-02](052-copd-spirometry/052.md#052-c3-02), [052-C3-03](052-copd-spirometry/052.md#052-c3-03), [052-C4-01](052-copd-spirometry/052.md#052-c4-01) | 81 | [052-C5-01](052-copd-spirometry/052.md#052-c5-01): Both rates depend on a structured FEV1/FVC value, but spirometry is frequently done on stand-alone devices or in outside pulmonary function labs, and the result is often held as a scanned or PDF… |

## Blocked by Non-Technical Issues

These measures can't be converted until a non-technical issue, such as a licence or data that
doesn't exist in any EHR, is resolved. Their score is the technical effort once that happens.

None.

## Not Assessed

None.
