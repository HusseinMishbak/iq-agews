# IQ-AgEWS Project Management Documentation

**Document ID:** IQ-PM-000 | **Version:** 0.1 | **Status:** Draft for Project Owner Review  
**Prepared:** 2026-12-13 | **Baseline:** `main` at `efc6ec9fac20898cee984e28a8a25f42a54fb6ac`  
**Approval authority:** TBD. No document in this package is approved or effective.

## Purpose

This is an evidence-based, provisional management-documentation baseline for the Iraqi Agricultural Early Warning System (IQ-AgEWS). It is tailored to the project's current prototype, research, and shadow-trial stage. It does not claim PMI certification, formal compliance certification, government endorsement, or national operational authorization.

## الملخص التنفيذي بالعربية

راجع [الملخص التنفيذي العربي](EXECUTIVE_SUMMARY_AR.md) للاطلاع على هدف الحزمة ونتيجة التقييم الأولي والقرارات المطلوبة.

## Reference framework

Primary reference: PMI, **A Guide to the Project Management Body of Knowledge (PMBOK® Guide) — Eighth Edition**, published November 2025, including The Standard for Project Management. PMI identifies six core principles and seven performance domains: Governance, Scope, Schedule, Finance, Stakeholders, Resources, and Risk. See [PMI's official guide page](https://www.pmi.org/standards/pmbok).

Supporting references: ISO 21502:2020 (project management guidance), ISO 31000:2018 (risk management), ISO 9001:2015 quality-management principles, ISO/IEC 27001:2022 information-security management principles, and relevant WMO/FAO guidance. Applicable editions and external references must be checked before formal approval. PMI copyrighted text is not reproduced.

## Evidence convention

- **Verified in repository:** directly evidenced by a repository artefact, code, test, workflow, or dated report.
- **Partially verified:** some evidence exists, but implementation or effectiveness remains incomplete.
- **Not evidenced:** the public repository does not establish that the practice exists; this is not proof that no off-repository practice exists.
- **Pending external validation:** requires institutional, legal, financial, scientific, or independent review.
- **TBD:** information required from an authorized person or institution.
- **N/A:** applicability decision and rationale recorded.

## Document status convention

Draft → In Review → Approved → Effective → Superseded. Each transition requires reviewer/approver, date, and evidence. No approval may be inferred from document creation.

## Baseline facts and boundaries

- Repository: [HusseinMishbak/iq-agews](https://github.com/HusseinMishbak/iq-agews), default branch `main`.
- Project scope: agricultural early-warning and decision-support capability for Iraq; repository configuration/status reports currently represent 18 governorates.
- Main technical chain: data ingestion, indicators, triggers, pipeline, verification, alerts, protocols, reporting and operations. See [Architecture](../ARCHITECTURE.md).
- Current project records identify human health as archived/out of current scope. Animal disease is an agricultural/veterinary risk.
- Some hazards are contextual, exploratory, or disabled. These controls must not be bypassed.
- Warning thresholds and protocols are documented as provisional/not officially approved; CAP outputs remain Test and warning activation is gated.
- Institutional data-needs documentation states that no signed data-sharing agreements or live institutional data flow are currently evidenced.
- The drought protocol remains a draft; proposed RACI and simulated exercise do not establish institutional approval.
- The drought shadow-trial report records three initial entries dated 2026-12-13; criteria were not agreed/locked and field observers were not assigned in that report.
- National operational expansion is conditional on further trial evidence and independent assurance.

## Document register

| ID | Document | Purpose | Status |
|---|---|---|---|
| IQ-PM-001 | [Project Charter](01-initiation/PROJECT_CHARTER.md) | Authorization proposal and boundaries | Draft |
| IQ-PM-002 | [Business Case & Benefits](01-initiation/BUSINESS_CASE_AND_BENEFITS.md) | Rationale and benefit hypotheses | Draft; financial case incomplete |
| IQ-PM-003 | [Governance Framework](02-governance/GOVERNANCE_FRAMEWORK.md) | Bodies, authority and escalation | Draft |
| IQ-PM-004 | [PMO, Organization & RACI](02-governance/PMO_ORGANIZATION_AND_RACI.md) | Role and accountability proposal | Draft |
| IQ-PM-005 | [Integrated Project Management Plan](03-planning/PROJECT_MANAGEMENT_PLAN.md) | Tailored delivery and control approach | Draft |
| IQ-PM-006 | [Scope, WBS & Deliverables](03-planning/SCOPE_WBS_DELIVERABLES.md) | Work decomposition and acceptance | Proposed baseline |
| IQ-PM-007 | [Roadmap & Schedule](03-planning/ROADMAP_AND_SCHEDULE.md) | Technical roadmap and schedule controls | Draft |
| IQ-PM-008 | [Financial Management](04-finance/FINANCIAL_MANAGEMENT_FRAMEWORK.md) | Cost model and budget governance | Draft; amounts TBD |
| IQ-PM-009 | [Stakeholder Register](05-stakeholders/STAKEHOLDER_REGISTER_AND_ENGAGEMENT.md) | Stakeholder analysis and engagement | Draft |
| IQ-PM-010 | [Risk Plan & Register](06-risk/RISK_MANAGEMENT_PLAN_AND_REGISTER.md) | Project-level risks and responses | Draft |
| IQ-PM-011 | [Quality & Scientific Validation](07-quality/QUALITY_AND_SCIENTIFIC_VALIDATION.md) | Quality gates and scientific integrity | Draft |
| IQ-PM-012 | [Resource Management](08-resources/RESOURCE_MANAGEMENT_PLAN.md) | People, skills and infrastructure | Draft |
| IQ-PM-013 | [Communications Plan](09-communications/COMMUNICATIONS_AND_REPORTING_PLAN.md) | Reporting and communication controls | Draft |
| IQ-PM-014 | [Change & Configuration Control](10-controls/CHANGE_AND_CONFIGURATION_CONTROL.md) | Change decisions and traceability | Draft |
| IQ-PM-015 | [Data Governance](11-data/DATA_GOVERNANCE_PLAN.md) | Source, access, quality and retention | Draft |
| IQ-PM-016 | [Operational Readiness & Handover](12-transition/OPERATIONAL_READINESS_AND_HANDOVER.md) | Pilot-to-operation gates | Draft |
| IQ-PM-017 | [KPI & Benefits Measurement](13-performance/KPI_AND_BENEFITS_MEASUREMENT.md) | Performance and outcomes | Draft |
| IQ-PM-018 | [AI Agent Governance](14-ai-governance/AI_AGENT_GOVERNANCE.md) | Safe AI-assisted roles | Proposed |
| IQ-PM-019 | [Preliminary PMI Alignment](15-assessment/PRELIMINARY_PMI_ALIGNMENT_ASSESSMENT.md) | Initial evidence-based diagnostic | Preliminary |
| IQ-PM-020 | [Evidence Register](15-assessment/EVIDENCE_REGISTER.csv) | Claim-to-evidence traceability | Initial |
| IQ-PM-021 | [Decision Register](10-controls/DECISION_REGISTER.csv) | Decisions requiring authorization | Initial |
| IQ-PM-022 | [Early Warning and Anticipatory Action Governance](12-transition/EARLY_WARNING_AND_ANTICIPATORY_ACTION_GOVERNANCE.md) | Separate warning authority from system signal and action approval | Draft |
| IQ-PM-023 | [Document Register](00-document-control/DOCUMENT_REGISTER.csv) | Controlled list of documents, owners and approval status | Initial |
| IQ-PM-024 | [Risk Register](06-risk/RISK_REGISTER.csv) | Working project risk register | Initial |
| IQ-PM-025 | [Requirements Management Plan](03-planning/REQUIREMENTS_MANAGEMENT_PLAN.md) | Requirements lifecycle, baseline, traceability and acceptance | Draft |
| IQ-PM-026 | [Procurement and Contract Management Plan](04-finance/PROCUREMENT_AND_CONTRACT_MANAGEMENT_PLAN.md) | Procurement and supplier controls; no purchases authorized | Draft |

| IQ-PM-036 | [PMO Activation Roadmap and Dashboard Specification](16-pmo-operations/PMO_ACTIVATION_AND_DASHBOARD_SPECIFICATION.md) | 30/60/90-day activation plan, operating cadence and controlled dashboard metrics | Draft |

### Standalone PMO dashboard prototype

The public read-only prototype source is in [pmo_dashboard/](../../pmo_dashboard/). The Pages publisher copies the interface and public CSV register snapshot to the independent `/pmo/` route. It is not a private PMO workspace or part of the warning console.

These documents supplement, and do not replace, the authoritative technical records: `README.md`, `docs/ROADMAP.md`, `docs/STATUS.md`, `docs/ARCHITECTURE.md`, `docs/OPERATIONS.md`, `docs/INSTITUTIONAL_DATA_NEEDS.md`, and the dated technical reports.

## Approval block

| Role | Name | Approval evidence | Date |
|---|---|---|---|
| Project Sponsor | TBD | Pending appointment | TBD |
| Project Owner | Hussein Mishbak (repository owner; formal mandate to be confirmed) | Pending review | TBD |
| Project Manager | TBD | Pending appointment | TBD |
| Scientific Authority | TBD | Pending appointment | TBD |
| Institutional Operating Authority | TBD | Pending designation | TBD |
