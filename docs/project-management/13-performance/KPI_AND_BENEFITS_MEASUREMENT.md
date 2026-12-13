# KPI and Benefits Measurement Framework — IQ-AgEWS

**Document ID:** IQ-PM-017 | **Version:** 0.1 | **Status:** Draft; baselines and targets require approval

## 1. Measurement principles

Distinguish outputs, outcomes and benefits; system performance from scientific skill; use approved definitions and reproducible calculations; record source, owner, timestamp, denominator, exclusions and limitations; do not set arbitrary targets; agree criteria before evaluation begins.

## 2. Project delivery KPIs

| KPI | Definition | Source | Frequency | Target |
|---|---|---|---|---|
| Milestone completion | Accepted milestones / milestones due in period | Approved schedule/gate records | Monthly | TBD |
| Deliverable acceptance | Deliverables accepted / submitted deliverables | Acceptance register | Monthly | TBD |
| Schedule variance | Actual/forecast finish vs approved baseline | Schedule | Monthly | TBD |
| Cost variance | Actual cost vs planned value on approved accounting basis | Finance system | Monthly | TBD |
| Open critical risks | Count of unresolved critical risks | Risk register | Weekly | 0 at launch gate |
| Change cycle time | Median calendar days from submission to decision | Change register | Monthly | TBD |
| Requirements traceability | Approved requirements linked to WBS, deliverable and test / total approved requirements | Traceability matrix | Monthly | TBD |

## 3. Data and technical KPIs

| KPI | Definition | Owner | Target |
|---|---|---|---|
| Ingestion success | Successful eligible ingestion runs / scheduled eligible runs | Data Lead | TBD |
| Data freshness | Age of latest valid observation against source-specific rule | Data/Operations Lead | TBD per source |
| Data completeness | Valid expected records / expected records for defined coverage | Data Lead | TBD |
| Provenance completeness | Records with source, acquisition time, version and licence metadata / records used | Data Lead | TBD |
| Service availability | Available service minutes / agreed service minutes, excluding approved maintenance | Operations Lead | TBD after hosting/SLA |
| Restore success | Successful restores / scheduled restore tests | Operations Lead | 100% of mandatory tests before launch |
| Defect escape rate | Production defects not found before release / total defects found | QA Lead | TBD |

## 4. Scientific and warning KPIs

Use hazard-specific definitions and approved verification protocols. Candidate measures include Probability of Detection (POD), False Alarm Ratio (FAR), Critical Success Index (CSI), precision/recall, forecast calibration, lead time, spatial coverage, bias/error by region/season/horizon, and data availability.

No universal target is assigned. Competent scientific and institutional authorities must set targets before evaluation. The repository's current drought results and overlap limitations remain visible in `docs/STATUS.md` and the phase reports.

## 5. Anticipatory-action and institutional KPIs

| KPI | Formula / interpretation | Owner | Target |
|---|---|---|---|
| Alert-to-decision time | Authorized decision timestamp minus validated alert timestamp | Warning Authority | TBD |
| Decision-to-action time | First evidenced action timestamp minus decision timestamp | Action Lead | TBD |
| Action completion | Approved actions completed and evidenced / approved actions due | Institutional Lead | TBD |
| Protocol approval | Number of hazard protocols formally approved | Institutional Lead | TBD |
| Authorized data feeds | Feeds with valid agreement/licence and passing QA | Data Governance Lead | TBD |
| User adoption | Active trained users in defined period | Product/MEAL Lead | TBD |
| Training completion | Participants completing required training / scheduled | Training Lead | TBD |

## 6. Benefits register

| Benefit | Benefit owner | Baseline | Target | Review |
|---|---|---|---|---|
| Earlier agricultural risk awareness | Competent agricultural authority | TBD | TBD | Seasonal |
| Improved anticipatory-action coordination | Authorized response institution | TBD | TBD | After event / quarterly |
| Better traceability and transparency | Operating authority / scientific panel | TBD | TBD | Quarterly |
| Stronger institutional data sharing | Data-owning agencies | No signed agreements evidenced in current register | TBD | Quarterly |
| Resilient sustained service | Operating authority | National arrangements not evidenced | TBD | Quarterly |

## 7. Measurement governance

A KPI dictionary must define numerator, denominator, exclusions, source, timestamp, calculation code, owner, reviewer, target authority and version. Independent evaluators must have access to reproducible evidence, subject to data agreements.

## 8. Review

Use monthly project reviews, hazard-specific scientific reviews, seasonal trial evaluations and annual benefits reviews after operational transition. KPI thresholds do not override the authorized warning authority's decision.
