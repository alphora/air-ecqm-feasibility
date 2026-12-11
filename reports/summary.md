# Feasibility Summary

Scores measure how hard each measure is to convert to a FHIR eCQM. The class comes from the most
serious terminology, data model, CQL or MADiE finding (C1–C4), and more work places a measure lower
within its class. Non-technical concerns (C5) don't change the score: serious ones are listed as
flags, and blockers are listed separately below (ADR-0013).

## Measures by Effort Class

| Measure | Title | Score | Class | Set by | Workload | Flags |
| --- | --- | --- | --- | --- | --- | --- |
| [279](279-osa-therapy-adherence/279.md) | Sleep Apnea: Assessment of Adherence to Obstructive Sleep Apnea (OSA) Therapy | 69 | Moderate feasibility | C1-03, C1-04, C1-05, C2-03, C2-04, C2-05, C3-02, C3-03 | 79 | C5-01: The objective adherence data the measure prefers (CPAP usage downloads) is held in manufacturer or DME telemonitoring portals, and the prescription is often written or filled through a DME supplier…; C5-02: The measure is copyrighted by the AASM, and its text allows reproduction only 'without modification' and for noncommercial purposes (p. |
| [503](503-pam-gains/503.md) | Gains in Patient Activation Measure (PAM) Scores at 12 Months | 69 | Moderate feasibility | C1-01, C1-05, C2-01, C3-01, C3-02, C4-01 | 78 | C5-01: The PAM is a proprietary, licensed instrument.; C5-02: The measure depends on data most EHRs do not hold. |
| [277](277-osa-severity-assessment/277.md) | Sleep Apnea: Severity Assessment at Initial Diagnosis | 51 | Low feasibility | C3-01 | 63 | C5-01: AHI, RDI and REI come from polysomnography or home sleep apnea tests, which are performed in sleep labs or by testing vendors and are reported in a sleep study report, often as a PDF or narrative…; C5-02: The measure's copyright statement allows reproduction and distribution of the measure 'without modification' for noncommercial purposes, says the AASM is solely responsible for its maintenance, and… |
| [398](398-optimal-asthma-control/398.md) | Optimal Asthma Control | 48 | Low feasibility | C2-02 | 84 | C5-01: The four instruments carry copyright or trademark notices: ACT (copyright 2002 QualityMetric, trademark), C-ACT (copyright 2007 GlaxoSmithKline), ATAQ (copyright 2005 Merck Sharp & Dohme), and ACQ… |
| [052](052-copd-spirometry/052.md) | Chronic Obstructive Pulmonary Disease (COPD): Spirometry Evaluation and Long-Acting Inhaled Bronchodilator Therapy | 46 | Low feasibility | C3-01 | 105 | C5-02: Structured FEV1/FVC values are often held in pulmonary function lab systems, scanned reports or documents rather than as discrete EHR results, and the numerator allows results from any time before… |

## Blocked by Non-Technical Issues

These measures can't be converted until a non-technical issue, such as a licence or data that
doesn't exist in any EHR, is resolved. Their score is the technical effort once that happens.

None.

## Not Assessed

None.
