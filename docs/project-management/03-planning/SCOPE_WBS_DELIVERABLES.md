# Scope, Work Breakdown Structure and Deliverables — IQ-AgEWS

**Document ID:** IQ-PM-006 | **Version:** 0.1 | **Status:** Proposed; not approved as scope baseline

## 1. Scope statement

IQ-AgEWS develops an agricultural early-warning and decision-support capability that integrates authorized data, applies documented agricultural risk indicators, communicates uncertainty and limitations, supports institution-led activation/response workflows, and produces evidence for monitoring and evaluation.

The scope follows `docs/AGRICULTURAL_SCOPE.md` and the current README. Human health is archived/out of current scope. Flood is context-only in current documentation; agricultural fires are programmed but disabled; exploratory thresholds must not raise warning levels. These restrictions are part of the scope boundary.

## 2. In-scope workstreams

1. Governance, project controls and institutional coordination.
2. Stakeholder discovery, requirements and acceptance.
3. Data source governance, ingestion, quality control and provenance.
4. Agricultural and environmental indicators.
5. Risk triggers, calibration and scientific verification.
6. Warning lifecycle, approval gates, action protocols and reporting.
7. User interface, localization and knowledge products.
8. Software quality, security and release engineering.
9. Shadow trial and independent evaluation.
10. Operational readiness, support, continuity and transition.
11. Monitoring, evaluation, accountability, learning and benefits.

## 3. Exclusions

Official government warning issuance before delegation; unapproved use of disabled/exploratory/context-only hazards; human-health processing as current operational scope; unauthorized/unlicensed datasets; automated execution of public-sector response actions; unapproved procurements or commitments; geographic/hazard expansion without a separate readiness and data-validation decision.

## 4. High-level WBS

| WBS | Work package | Main outputs | Acceptance authority |
|---|---|---|---|
| 1.0 | Governance and controls | Charter, PM plan, baselines, registers and reports | Sponsor |
| 1.1 | Initiation | Mandate, objectives and business case | Sponsor |
| 1.2 | Project controls | WBS, schedule, budget, risk/change/decision logs | Sponsor / PM |
| 1.3 | Institutional governance | Terms of reference, delegation and RACI | Competent institutions |
| 2.0 | Stakeholders and requirements | Validated needs, requirements and traceability | Project Owner / users |
| 3.0 | Data governance and integration | Approved source register, agreements, pipelines and QC | Data owner / Data Authority |
| 4.0 | Scientific risk intelligence | Methods, indicators, calibration and verification | Scientific Authority |
| 5.0 | Warning and anticipatory action | Approved protocols, activation workflow and task tracking | Warning Authority |
| 6.0 | Product/software delivery | Interface, reports, data products and releases | Project Owner / users |
| 7.0 | Quality and security assurance | Test, scientific and security evidence | QA / independent authority |
| 8.0 | Pilot and field evaluation | Agreed shadow trial and evaluation report | Sponsor / partner institutions |
| 9.0 | Operational transition | Hosting, staffing, support, BCP/DR and handover | Operating Authority |
| 10.0 | Benefits and closure | KPI results, lessons, benefit ownership and closure | Sponsor |

## 5. WBS Dictionary minimum fields

Each leaf-level WBS item must have: WBS code/title; purpose/boundaries; deliverable; entry criteria/dependencies; activities and estimate basis; accountable owner/supporting roles; acceptance criteria/authority; test/evidence; risks/assumptions; planned dates; cost/resource estimate; and baseline version.

This WBS is a proposed decomposition. It is not yet a dated, resourced or cost-approved baseline.

## 6. Requirements traceability

Each requirement has a unique ID and links:
Objective → stakeholder/user source → requirement → WBS package → deliverable → test/acceptance criterion → evidence location → change history.

A requirement is not complete solely because related code exists.

## 7. Acceptance and scope-change control

Hazard-specific scientific acceptance remains governed by current method records and competent domain authorities. New hazards, geography, data sources, protocols, user groups or public-warning capability require a change request and approvals under IQ-PM-014. No thresholds are approved by this document.
