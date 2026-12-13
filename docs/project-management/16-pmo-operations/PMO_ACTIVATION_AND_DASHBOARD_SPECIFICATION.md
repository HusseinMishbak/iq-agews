# PMO Activation Roadmap and Dashboard Specification — IQ-AgEWS

**Document ID:** IQ-PM-036 | **Version:** 0.1 | **Status:** Draft; activation and approval pending  
**Document owner:** PMO Lead (proposed) | **Approval authority:** Project Sponsor / authorized governance body (TBD)

## 1. Purpose and status

This document turns the proposed PMO structure and project-control registers into an activation sequence and a specification for a management dashboard.

It is a management design, not evidence that a staffed PMO, approved project baselines, a funded programme, or a live dashboard currently exists. The 30/60/90-day periods below begin only after a formal authorization date (T0) and appointment of accountable role-holders. They are planning windows, not commitments or approved calendar dates.

The dashboard is a read-only management view over controlled records. It is not an operational early-warning console, does not calculate or change scientific thresholds, and must not issue, publish, activate, or cancel an official warning.

## 2. Activation prerequisites

Before the PMO is treated as operational, the Sponsor or competent authority should:

1. Approve the Project Charter and confirm the mandate, objectives, boundaries, funding route and decision limits.
2. Appoint the Project Manager and PMO Lead, and formally designate the scientific, data, technical, quality/security, institutional, finance and operations authorities needed for the current stage.
3. Approve the governance structure, RACI, escalation path, delegated authorities and conflict-of-interest controls.
4. Confirm the authoritative versions of project scope, requirements, WBS, milestone schedule, cost plan and resource plan. Until approved, show these as draft or not baselined.
5. Confirm whether institutional agreements, data permissions, legal reviews, trial permissions and any off-repository approvals exist. Repository absence is not proof that no external instrument exists.
6. Agree the reporting recipients, information classification, access controls and records-retention arrangements.

No person is deemed appointed by appearing in a draft RACI. No expenditure, procurement, official-warning authority or institutional commitment is granted by this document.

## 3. PMO activation roadmap

| Window from T0 | Workstream | Required activities | Evidence / exit condition |
|---|---|---|---|
| Days 0–30 | Mandate and governance | Approve charter; appoint accountable roles; confirm delegations, RACI, escalation and meeting cadence | Signed charter/mandate; appointment record; approved governance and RACI |
| Days 0–30 | Scope and requirements | Validate objectives, exclusions, requirements, acceptance criteria, WBS and deliverable owners | Approved scope baseline; requirements traceability; WBS dictionary |
| Days 0–30 | Project controls | Validate registers; assign real owners and due dates; agree status rules and reporting pack | Controlled registers; first approved status report; decision and action workflow |
| Days 0–30 | Schedule, cost and resources | Develop an activity-level, dependency-linked schedule; estimate cost and resources; identify assumptions and reserves | Approved schedule and cost baselines, or formally recorded reason and recovery plan |
| Days 31–60 | Data and institutional readiness | Confirm data owners, authority, licences, quality, frequency and lawful access; progress formal agreements | Approved source register and evidence of permissions / signed agreements where required |
| Days 31–60 | Shadow-trial design | Lock objectives, sites, period, eligible observations, sample rules, evaluation criteria, field observers, escalation and stop rules before the trial | Approved trial protocol and named, authorized observers |
| Days 31–60 | Quality and resilience | Execute planned software verification; arrange independent scientific/security review; test backup and restore in an institution-controlled environment | Version-specific test evidence; review reports; witnessed recovery evidence |
| Days 31–60 | Dashboard pilot | Populate dashboard from validated records; confirm formulas, access, freshness and limitations with data owners | Reconciled dashboard prototype; metric owners sign off their data definitions |
| Days 61–90 | Evidence and assurance | Review trial evidence against the pre-agreed protocol; address defects and residual risks; verify data provenance and scientific limitations | Trial evaluation report; defect disposition; risk acceptance or treatment decisions |
| Days 61–90 | Operational readiness | Review hosting, staffing, support, incident response, security, continuity, training, data agreements and handover | Completed readiness checklist with evidence and accountable acceptance |
| Days 61–90 | Governance gate | Present evidence and options to the Sponsor / competent authority | Recorded decision: continue research, repeat/extend shadow trial, authorize a bounded pilot, defer, or stop |

### 3.1 Stage gates

- **G0 — Mandate:** no formal PMO activation without an approved charter, sponsor/authority, named Project Manager and delegated limits.
- **G1 — Baseline:** no performance claims based on schedule or cost variance until the relevant baselines are approved.
- **G2 — Shadow-trial readiness:** no trial is treated as evaluative until protocol, criteria, sample rules, data permissions, site and observers are approved in advance.
- **G3 — Evidence acceptance:** no scientific or operational claim is accepted solely because a software build or CI run passes.
- **G4 — Operational transition:** no operational deployment or official warning function without independent assurance, completed readiness evidence, named operating authority and explicit written authorization.

A gate may be deferred or rejected. Passing one gate does not automatically authorize the next.

## 4. Dashboard users and views

| View | Intended audience | Main questions | Access |
|---|---|---|---|
| Executive overview | Sponsor / Steering Committee | Is the project within approved boundaries? What decisions, risks and dependencies need intervention? | Read-only |
| PMO delivery control | Project Manager / PMO | What is due, late, blocked, unaccepted or awaiting a decision? | PMO edit access to controlled records; dashboard itself read-only |
| Finance and resources | Authorized budget holder / Finance / Resource Lead | What is approved, committed, spent, forecast, available or unfilled? | Restricted to authorized roles |
| Science and data assurance | Scientific Authority / Data Governance / QA | Are evidence, provenance, method validation and trial criteria adequate? | Domain-specific read and approval rights in source records |
| Institutional and operational readiness | Institutional Lead / Operating Authority | Are permissions, agreements, people, procedures and continuity in place? | Restricted; approval authority remains with the competent institution |

The initial dashboard should be Arabic-first with right-to-left layout and a clear English option for technical and institutional collaboration. It should work on desktop and mobile, but no public-facing operational dashboard is implied.

## 5. KPI and dashboard metric definitions

Every metric must identify its formula, unit, source, accountable owner, update frequency, baseline version, data timestamp and limitations. Targets and tolerances remain **TBD** until approved by the authority named in the KPI dictionary.

| Metric | Definition / calculation | Source of truth | Display rule before baseline or validation |
|---|---|---|---|
| Milestone delivery | Accepted milestones due in period ÷ milestones due in period | Approved schedule and milestone register | **Not rated** until dates and acceptance are approved |
| Deliverable acceptance | Accepted deliverables ÷ deliverables formally submitted | WBS / deliverable acceptance evidence | Show count only where submissions and acceptances are recorded |
| Requirements traceability | Approved active requirements linked to deliverables and verification ÷ approved active requirements | Requirements traceability matrix | Do not score draft or unapproved requirements |
| Overdue actions | Open actions past an approved due date | Action log | Count only assigned actions with valid due dates |
| Pending decisions | Decisions awaiting an authorized decision, with age where request date exists | Decision register | Do not infer approval from discussion or a GitHub comment |
| Open issues | Open issues by severity, owner and age | Issue log | Do not populate from hypothetical issues |
| Risk exposure | Open risks by approved severity; overdue responses; residual exposure | Risk register | Initial ratings are provisional until owners validate them |
| Change control | Change requests by status, age and disposition | Change request register | Distinguish proposed, under review, approved, rejected and implemented |
| Cost performance | Actual and forecast cost compared with approved time-phased cost baseline | Finance records and cost estimate register | **Not rated** without approved budget, accounting basis and actuals |
| Resource coverage | Required roles/capacity compared with formally assigned capacity | Resource register | Vacant/TBD is not represented as a named person or committed FTE |
| Data readiness | Sources with confirmed authority, licence, quality checks and usable feed status | Data Governance Plan and `docs/INSTITUTIONAL_DATA_NEEDS.md` evidence | Distinguish not requested, pending permission, approved, connected and verified; missing evidence is not a zero score |
| Shadow-trial compliance | Eligible observations meeting the locked protocol ÷ eligible observations | Approved protocol and trial log | No compliance score before protocol, criteria and observers are approved |
| Software verification | Pass/fail outcome for a named commit and workflow run | GitHub Actions / test report | Always display commit SHA, run date and test scope; CI success is not scientific validation |
| Scientific assurance | Independent review findings and their disposition | Scientific validation records | No green status without an authorized scientific reviewer and accepted evidence |
| Operational readiness | Accepted readiness controls ÷ applicable controls | Operational readiness checklist | Do not claim ready from a partially completed checklist |
| Benefits realization | Actual outcome against an approved benefit baseline and measurement method | KPI dictionary / benefits records | Hypotheses are not reported as realized benefits |

**Important:** Do not calculate schedule variance, cost variance, SPI, CPI, trial compliance or benefits realization where the required approved baseline or source evidence does not exist. Display **Not baselined**, **Pending evidence** or **Not rated** rather than a misleading 0%, green, amber or red result.

## 6. Status and escalation rules

Use the following status vocabulary:

- **Not baselined:** the relevant baseline or target has not been approved.
- **Pending evidence:** information is incomplete or awaiting independent / institutional confirmation.
- **Not rated:** the metric cannot yet be assessed using an agreed method.
- **On track / Watch / Off track:** use only after tolerances, ownership and reporting periods are approved.
- **Accepted / Rejected / Deferred:** formal gate or decision outcomes, recorded with authority and date.

Colour is secondary to the written status. Do not assign green, amber or red through arbitrary percentages. Numerical thresholds must be approved and documented in the relevant control plan. Any safety, scientific-integrity, data-permission or warning-authority issue must be escalated under the approved procedure regardless of a dashboard score.

## 7. Data model and source-of-truth map

The dashboard should read from controlled records rather than maintain competing manual copies.

| Data object | Authoritative source |
|---|---|
| Document status and approval | `00-document-control/DOCUMENT_REGISTER.csv` |
| Scope, work packages and deliverables | `03-planning/SCOPE_WBS_DELIVERABLES.md`; `WBS_DICTIONARY.csv` |
| Requirements and verification links | `REQUIREMENTS_TRACEABILITY.csv` |
| Milestones and schedule | `MILESTONE_REGISTER.csv`; approved schedule baseline |
| Costs and budget | `COST_ESTIMATE_REGISTER.csv`; authorized finance records |
| Stakeholders and engagement | `STAKEHOLDER_REGISTER.csv` and engagement plan |
| Roles and capacity | `RESOURCE_REGISTER.csv` and approved appointment records |
| Risks | `06-risk/RISK_REGISTER.csv` |
| Issues, actions and decisions | `ISSUE_LOG.csv`, `ACTION_LOG.csv`, `DECISION_REGISTER.csv` |
| Change control | `CHANGE_REQUEST_REGISTER.csv` and change-control records |
| Assumptions and dependencies | `ASSUMPTION_DEPENDENCY_LOG.csv` |
| Performance indicators | `KPI_DICTIONARY.csv` and approved measurement records |
| Claim-to-evidence traceability | `15-assessment/EVIDENCE_REGISTER.csv` |
| Technical verification / readiness | Version-specific GitHub Actions, technical status, operations and dated assurance reports |

Each dashboard record should carry, where applicable: unique ID, source reference, reporting period, observed/updated timestamp, owner, reviewer/approver, status, baseline version, formula version, unit, data-quality note and limitation. Keep a traceable route from every displayed figure to its source record.

## 8. Reporting cadence

| Cadence | Meeting / report | Minimum content |
|---|---|---|
| Weekly | PMO working review | Milestones, work-package progress, blockers, actions, issues, risks, changes and decisions |
| Monthly | Sponsor / Steering Committee review | Executive status, forecast, funding/resources, risk exposure, institutional dependencies, gate readiness and decisions required |
| At each gate | Formal gate review | Entry criteria, evidence pack, exceptions, residual risks, acceptance and recorded decision |
| Immediate | Critical escalation | Safety or scientific-integrity concern, data-permission breach, security incident, unauthorized warning or material governance breach |

Cadence and recipients must be approved. The PMO must not invent status where an owner has not supplied evidence; it should flag missing reporting as a control issue.

## 9. Governance, permissions and audit trail

- Sponsor / Steering Committee: read executive views and decide matters within formally delegated authority.
- Project Manager / PMO: maintain project-control registers and publish reports; cannot self-approve reserved scientific, financial, institutional or official-warning decisions.
- Scientific Authority: approve scientific methods and validation conclusions in the designated record.
- Data Owner / Data Governance Lead: approve data authority, permitted use, quality and retention in the designated record.
- Finance / Procurement Authority: approve budgets and procurement only within documented delegation.
- Operating / Warning Authority: retain exclusive authority assigned by the competent institution for operational service acceptance and official warnings.
- Technical team: provide code, test, security and operations evidence; implementation does not equal independent acceptance.
- AI agents: may draft, summarize, flag anomalies and prepare recommendations. They must not approve baselines, spend, procurement, appointments, scientific thresholds, official warnings, gate acceptance or closure of reserved decisions.

For this repository-based stage, changes to controlled documents should be versioned in Git and reviewed through pull requests. Decisions and approvals must identify the human authority, date, scope and evidence. Never store credentials, private personal data or restricted operational information in public project files. A future live dashboard requires an access-controlled data store and audit logging approved by the project security and data authorities.

## 10. Dashboard acceptance criteria

The dashboard may be accepted for management use only when:

1. Every metric has an approved definition, accountable owner, source and update frequency.
2. Every displayed figure links to its source and identifies the reporting period and last update.
3. Unapproved baselines, missing records and stale data are visibly identified; they are not silently converted to zero.
4. Targets, thresholds and escalation rules are approved by the correct authority.
5. Role-based access, data classification, retention and audit logging are tested.
6. Reconciliation checks show that dashboard totals match their source registers.
7. Arabic RTL and English views are reviewed for readability and accessibility.
8. No dashboard control can modify hazard classifications, thresholds, warning states, CAP message types or official-warning authority.
9. Security, backup and recovery arrangements are approved before any institutional or production deployment.
10. A named human owner accepts the dashboard and its limitations.

## 11. Initial decisions required

| Decision | Required authority | Current status |
|---|---|---|
| Approve charter and PMO mandate | Sponsor / competent authority | Pending |
| Appoint PM and PMO Lead | Sponsor / Project Owner within delegation | Pending |
| Approve role appointments and RACI | Sponsor / competent institutions | Pending |
| Approve scope, schedule and cost baselines | Authorized project governance | Pending |
| Approve KPI targets and tolerances | Relevant accountable authority | Pending |
| Approve shadow-trial protocol and observers | Scientific / institutional authority | Pending |
| Approve dashboard data access and security design | Data and security authorities | Pending |
| Accept dashboard for management use | Sponsor / delegated project authority | Pending |

## 12. References within the project

This document supplements, and does not replace:

- `02-governance/GOVERNANCE_FRAMEWORK.md`
- `02-governance/PMO_ORGANIZATION_AND_RACI.md`
- `03-planning/PROJECT_MANAGEMENT_PLAN.md`
- `10-controls/CHANGE_AND_CONFIGURATION_CONTROL.md`
- `12-transition/OPERATIONAL_READINESS_AND_HANDOVER.md`
- `12-transition/EARLY_WARNING_AND_ANTICIPATORY_ACTION_GOVERNANCE.md`
- `13-performance/KPI_AND_BENEFITS_MEASUREMENT.md`
- `14-ai-governance/AI_AGENT_GOVERNANCE.md`

**Approval note:** Version 0.1 is a proposed operating design only. It becomes effective only after the competent authority approves it and appoints accountable owners.


## 13. Prototype implementation note

A standalone static prototype is maintained in the repository under `pmo_dashboard/`. The GitHub Pages publisher copies it to the independent `/pmo/` route together with a snapshot of the public CSV registers and a manifest identifying the source commit. The prototype is read-only and has no login or write API. It is therefore a **public repository snapshot**, not a private internal PMO workspace.

Publication remains subject to merge of the reviewed changes and the existing explicit GitHub Pages publishing switch. Do not put personal, confidential or restricted institutional records in public project registers. A secured internal PMO dashboard would require a separately approved authenticated data service and access-control design.
